"""One global leased discovery task inside the existing monitoring worker."""
import uuid
from datetime import timedelta
from types import SimpleNamespace
from sqlalchemy import select, or_, func
from sqlalchemy.exc import IntegrityError
from services.monitoring.models import (DiscoveryScope,DiscoveryJob,InventoryAsset,DiscoveryObservation,Device,SnmpProfile,
    AuditLog,utcnow,utc_timestamp)
from services.monitoring.discovery_collector import scan,validate_network
from services.monitoring.discovery_service import save_observations,locate,location_index,lock_discovery


def enqueue(session,scope):
    existing=session.scalar(select(DiscoveryJob).where(DiscoveryJob.scope_id==scope.id,
        DiscoveryJob.status.in_(['queued','running'])))
    if existing: return existing
    count=session.scalar(select(func.count()).select_from(DiscoveryJob).where(DiscoveryJob.status=='queued'))
    if count>=16: raise ValueError('DISCOVERY_QUEUE_LIMIT')
    job=DiscoveryJob(scope_id=scope.id,status='queued')
    session.add(job);session.flush()
    return job


def claim_discovery(sessions):
    now=utcnow()
    try:
        with sessions() as db:
            lock_discovery(db)
            # Expired execution is failed, never silently replayed after an unknown partial scan.
            expired=db.scalars(select(DiscoveryJob).where(DiscoveryJob.status=='running',
                DiscoveryJob.lease_until<now).with_for_update(skip_locked=True)).all()
            for job in expired:
                job.status='failed';job.active_slot=None;job.finished_at=now;job.summary={'code':'LEASE_EXPIRED'}
            db.flush()
            if db.scalar(select(DiscoveryJob.id).where(DiscoveryJob.active_slot==1)):
                db.commit();return None
            scopes=db.scalars(select(DiscoveryScope).where(DiscoveryScope.enabled.is_(True),
                or_(DiscoveryScope.next_run_at.is_(None),DiscoveryScope.next_run_at<=now))
                .order_by(DiscoveryScope.id).limit(16).with_for_update(skip_locked=True)).all()
            for scope in scopes:
                enqueue(db,scope)
                scope.next_run_at=now+timedelta(seconds=scope.interval_seconds)
            job=db.scalar(select(DiscoveryJob).join(DiscoveryScope).where(DiscoveryJob.status=='queued',
                DiscoveryScope.enabled.is_(True)).order_by(DiscoveryJob.id).limit(1).with_for_update(skip_locked=True))
            if not job: db.commit();return None
            job.status='running';job.active_slot=1;job.lease_token=str(uuid.uuid4());job.lease_until=now+timedelta(seconds=240)
            token=job.lease_token; jid=job.id
            db.commit();return jid,token
    except IntegrityError:
        # The unique active slot fences simultaneous workers on different job rows.
        return None


async def run_discovery(sessions,claim):
    jid,token=claim
    with sessions() as db:
        job=db.get(DiscoveryJob,jid);scope=db.get(DiscoveryScope,job.scope_id)
        if job.lease_token!=token: return
        if not scope.enabled:
            lock_discovery(db)
            job.status='cancelled';job.active_slot=None;job.finished_at=utcnow();db.commit();return
        cidr,settings=scope.cidr,dict(scope.settings)
        switches=[]
        for did in settings.get('switch_ids',[])[:16]:
            device=db.get(Device,did);profile=db.get(SnmpProfile,did)
            if device and profile and profile.enabled and device.enabled and device.authorized and not device.identity_blocked and device.target_scope=='network' and device.target_kind in ('switch','router'):
                switches.append({'device_id':did,'host':device.host,'profile':SimpleNamespace(**{
                    k:getattr(profile,k) for k in ('secret_ref','version','port','context_name','timeout_seconds','deadline_seconds','max_rows')}),
                    'revision':profile.revision,'identity_revision':device.identity_revision,'kind':device.target_kind,'uplinks':settings.get('uplinks',{}).get(str(did),[])})
    try:
        scan_started_at = utcnow()
        rows,tables,errors=await scan(cidr,settings,switches)
        with sessions() as db:
            lock_discovery(db)
            job=db.scalar(select(DiscoveryJob).where(DiscoveryJob.id==jid).with_for_update())
            scope=db.scalar(select(DiscoveryScope).where(DiscoveryScope.id==job.scope_id).with_for_update())
            if job.status!='running' or job.lease_token!=token or utc_timestamp(job.lease_until)<utcnow(): return
            if not scope.enabled or scope.settings!=settings:
                job.status='cancelled';job.active_slot=None;job.finished_at=utcnow();db.commit();return
            # Discard switch data if monitoring authorization/configuration changed during I/O.
            valid=set()
            for item in switches:
                device=db.get(Device,item['device_id']);profile=db.get(SnmpProfile,item['device_id'])
                if device and profile and device.authorized and device.enabled and not device.identity_blocked and profile.enabled and device.host==item['host'] and profile.revision==item['revision'] and device.identity_revision==item['identity_revision']:
                    valid.add(device.id)
            tables=[t for t in tables if t['device_id'] in valid]
            rows=[r for r in rows if r.get('observer_device_id') is None or r['observer_device_id'] in valid]
            now=utcnow()
            locations=location_index(tables)
            written=save_observations(db,scope,rows,scan_started_at,jid,locations)
            # Refresh FDB location for retained imported bindings, without refreshing IP timestamps/liveness.
            for asset in db.scalars(select(InventoryAsset).where(InventoryAsset.scope_id==scope.id)):
                if asset.mac and not asset.binding_ended_at:
                    location=locate(asset.mac,locations)
                    asset.latest={**asset.latest,'location':{**location,'observed_at':now.isoformat()}}
                    if location['candidates'] or location['excluded_uplinks']:
                        db.add(DiscoveryObservation(asset_id=asset.id,job_id=jid,observed_at=now,data={
                            'ip':asset.latest.get('ip'),'mac':asset.mac,'sources':['snmp.fdb'],
                            'location':asset.latest['location'],'evidence':[{'source':'snmp.fdb','mac':asset.mac,
                                'location':asset.latest['location'],'binding_observed_at':asset.latest.get('ip_observed_at')}]}))
            job.status='partial' if errors else 'completed';job.active_slot=None;job.finished_at=now
            job.summary={'observations':written,'icmp_responses':sum(r.get('responsive') is True for r in rows),
                'addresses_probed':sum(r['source']=='icmp' for r in rows),'switches_collected':len(tables),
                'switch_evidence':[{'device_id':t['device_id'],'observed_at':t['observed_at'],
                    'excluded_uplinks':t['uplinks'],'unresolved_lldp':t['lldp_unresolved_local_ports']} for t in tables],
                'errors':errors,'arp_origin':'snmp_or_explicit_admin_import_only'}
            db.add(AuditLog(actor='monitor',action='discovery.finished',object_type='discovery_job',object_id=jid,detail=job.summary))
            db.commit()
    except Exception as exc:
        with sessions() as db:
            lock_discovery(db)
            job=db.scalar(select(DiscoveryJob).where(DiscoveryJob.id==jid).with_for_update())
            if job and job.status=='running' and job.lease_token==token:
                job.status='failed';job.active_slot=None;job.finished_at=utcnow()
                job.summary={'code':str(exc) if isinstance(exc,ValueError) and str(exc) in ('INVENTORY_LIMIT',) else 'DISCOVERY_FAILED'}
                db.commit()
