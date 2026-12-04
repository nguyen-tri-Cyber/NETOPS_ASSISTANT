"""Deterministic reads of saved inventory; no scan, inference or enrollment tools."""
import re
from sqlalchemy import select
from services.monitoring.models import InventoryAsset,DiscoveryObservation,AuditLog
from services.monitoring.discovery_service import inventory_evidence,asset_json
from shared.timestamps import utc_iso
from shared.contracts import sse


def discovery_evidence(session,limit=50,before_id=None,scope_id=None,asset_id=None):
    if asset_id:
        asset=session.get(InventoryAsset,asset_id)
        if not asset: return {'source':'postgresql.discovery','assets':[],'notice':'Asset not found'}
        observations=session.scalars(select(DiscoveryObservation).where(DiscoveryObservation.asset_id==asset_id,
            DiscoveryObservation.id<before_id if before_id else True).order_by(DiscoveryObservation.id.desc()).limit(limit+1)).all()
        return {'source':'postgresql.discovery','asset':asset_json(session,asset),
            'observations':[{'id':r.id,'at':utc_iso(r.observed_at),'data':r.data} for r in observations[:limit]],
            'next_before_id':observations[limit-1].id if len(observations)>limit else None,
            'notice':'Historical evidence only. Never infer direct attachment, Internet state or current liveness from cached bindings.'}
    return inventory_evidence(session,limit,before_id,scope_id)


def discovery_data_events(session,data,actor,text):
    if not re.search(r'\b(?:discovery|kiem ke|phat hien thiet bi|inventory|ip thay doi)\b',text): return None
    match=re.search(r'\b(?:asset|tai san)\s*#?\s*(\d+)\b',text)
    cursor=re.search(r'\bbefore_id\s*[:=]?\s*(\d+)\b',text)
    evidence=discovery_evidence(session,20,int(cursor[1]) if cursor else None,asset_id=int(match[1]) if match else None)
    assets=[evidence['asset']] if 'asset' in evidence else evidence.get('assets',[])
    lines=['Discovery / kiểm kê: chỉ đọc bằng chứng đã lưu. Không chạy quét hoặc cấp quyền monitoring.',
           'Không suy ra trạng thái Internet hay kết nối trực tiếp từ ARP/FDB; ICMP không phản hồi chưa đủ kết luận thiết bị offline.']
    if not assets: lines.append('Chưa có thiết bị discovery phù hợp đã lưu.')
    for asset in assets:
        latest=asset['latest'];location=latest.get('location',{})
        lines.append(f"Asset #{asset['id']}: IP={latest.get('ip') or 'chưa rõ'}, MAC={asset['mac'] or 'chưa rõ'}, "
            f"hostname={latest.get('hostname') or 'chưa có bằng chứng'}, loại={latest.get('device_type','unknown')}; "
            f"nguồn={','.join(latest.get('sources',[]))}; thấy gần nhất={asset['last_seen_at']}; "
            f"dữ liệu cũ={asset['stale']}; xung đột={latest.get('conflict',False)}; "
            f"vị trí={location.get('status','unknown')} {location.get('candidates',[])}; "
            f"monitoring={asset['monitoring_device_id'] or 'chưa đăng ký'}; IP đổi cần duyệt={asset['ip_change_requires_review']}.")
    if evidence.get('observations'):
        lines.extend(f"Lịch sử {r['at']}: IP={r['data'].get('ip')}, nguồn={r['data'].get('sources',[])}" for r in evidence['observations'])
    if evidence.get('next_before_id'): lines.append(f"Còn dữ liệu: hỏi discovery before_id {evidence['next_before_id']}"+ (f" asset {match[1]}" if match else ''))
    session.add(AuditLog(actor=actor,action='ai.discovery.read',object_type='inventory',detail={'returned':len(assets)}));session.commit()
    return [sse('tool_result',{'call_id':'discovery','name':'get_discovery','source':'postgresql','simulated':False,'ok':True,'data':evidence}),
            sse('delta',{'text':'\n'.join(lines)}),sse('done',{'status':'ok'})]
