"""Authenticated lab management; all mutation paths are administrator-only."""
import ipaddress
from typing import Literal
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from services.monitoring.models import (LabRoom, LabMembership, InventoryAsset, Device,
    DiscoveryScope, AuditLog, utcnow)
from services.monitoring.discovery_service import lock_discovery
from services.monitoring.discovery_collector import validate_network
from services.monitoring.lab_service import (room_json, asset_views, counts, switch_evidence,
    suggestion_for, fresh, NOTICE)


class RoomInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=120)
    location: str = Field(default='', max_length=240)
    expected_count: int = Field(default=0, ge=0, le=1000, strict=True)
    switch_id: int | None = Field(default=None, ge=1)
    port_indexes: list[int] = Field(default_factory=list, max_length=256)
    uplink_indexes: list[int] = Field(default_factory=list, max_length=32)
    archived: bool = False

    @field_validator('name','location')
    @classmethod
    def clean_text(cls, value, info):
        value = value.strip()
        if (info.field_name == 'name' and not value) or any(ord(c) < 32 for c in value):
            raise ValueError('Nội dung không được trống hoặc chứa ký tự điều khiển')
        return value

    @model_validator(mode='after')
    def ports(self):
        if any(type(p) is not int or not 1 <= p <= 2147483647 for p in self.port_indexes+self.uplink_indexes):
            raise ValueError('ifIndex phải là số nguyên dương')
        if set(self.port_indexes) & set(self.uplink_indexes):
            raise ValueError('Cổng phục vụ phòng không được trùng uplink')
        if not self.switch_id and (self.port_indexes or self.uplink_indexes):
            raise ValueError('Cần chọn switch trước khi khai báo cổng')
        self.port_indexes = sorted(set(self.port_indexes))
        self.uplink_indexes = sorted(set(self.uplink_indexes))
        return self


class AssignmentInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    asset_ids: list[int] = Field(min_length=1, max_length=100)
    confirmed: Literal[True]
    replace_existing: bool = False

    @field_validator('asset_ids')
    @classmethod
    def ids(cls, value):
        if len(set(value)) != len(value) or any(i < 1 for i in value):
            raise ValueError('Mã thiết bị phải duy nhất và dương')
        return value


class SuggestionItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    asset_id: int = Field(ge=1)
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')


class SuggestionInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmed: Literal[True]
    items: list[SuggestionItem] = Field(min_length=1, max_length=100)
    replace_existing: bool = False


class IdentityConfirmation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmed: Literal[True]
    expected_revision: int = Field(ge=1)
    ip: str = Field(max_length=15)


def install_lab_api(app, get_session, viewer, admin):
    def audit(db, actor, action, oid, detail):
        db.add(AuditLog(actor=actor, action=action, object_type='lab_room', object_id=oid, detail=detail))

    def room_or_404(db, rid):
        room = db.get(LabRoom, rid)
        if not room:
            raise HTTPException(404, 'Không tìm thấy phòng máy')
        return room

    def configure(db, data, rid=None):
        lock_discovery(db)
        room = room_or_404(db, rid) if rid else LabRoom()
        if data.switch_id:
            switch = db.get(Device, data.switch_id)
            if not switch or switch.target_kind != 'switch' or switch.target_scope != 'network':
                raise HTTPException(422, 'Thiết bị phụ trách phải là switch đã khai báo trong Hạ tầng mạng')
        for key,value in data.model_dump().items():
            setattr(room, key, value)
        if rid:
            room.revision += 1
        db.add(room)
        try:
            db.flush()
        except IntegrityError:
            raise HTTPException(409, 'Tên phòng máy đã tồn tại') from None
        return room

    @app.get('/api/v2/lab/rooms')
    def rooms(include_archived:bool=False, summary:bool=True, limit:int=Query(50,ge=1,le=100),
              after_id:int=Query(0,ge=0), session=Depends(get_session), actor=Depends(viewer)):
        query = select(LabRoom).where(LabRoom.id > after_id)
        if not include_archived:
            query = query.where(LabRoom.archived.is_(False))
        rows = session.scalars(query.order_by(LabRoom.id).limit(limit+1)).all()
        result = []
        for room in rows[:limit]:
            if not summary:
                result.append(room_json(room))
                continue
            assets = session.scalars(select(InventoryAsset).join(LabMembership).where(LabMembership.room_id == room.id)).all()
            result.append({**room_json(room),'counts':counts(asset_views(session, assets)),
                           'switch':switch_evidence(session,room)})
        return {'rooms':result, 'next_after_id':rows[limit-1].id if len(rows)>limit else None, 'notice':NOTICE}

    @app.post('/api/v2/lab/rooms',status_code=201)
    def create_room(data:RoomInput, session=Depends(get_session), actor=Depends(admin)):
        room = configure(session, data)
        audit(session,actor,'lab.room.create',room.id,room_json(room))
        session.commit()
        return room_json(room)

    @app.put('/api/v2/lab/rooms/{rid}')
    def update_room(rid:int,data:RoomInput,session=Depends(get_session),actor=Depends(admin)):
        room = configure(session,data,rid)
        audit(session,actor,'lab.room.update',rid,room_json(room))
        session.commit()
        return room_json(room)

    @app.get('/api/v2/lab/rooms/{rid}')
    def detail(rid:int,limit:int=Query(100,ge=1,le=200),after_id:int=Query(0,ge=0),
               session=Depends(get_session),actor=Depends(viewer)):
        room = room_or_404(session,rid)
        assets = session.scalars(select(InventoryAsset).join(LabMembership).where(
            LabMembership.room_id == rid).order_by(InventoryAsset.id)).all()
        views = asset_views(session,assets)
        page = [a for a in views if a['id'] > after_id]
        return {**room_json(room),'assets':page[:limit],'counts':counts(views),
                'next_after_id':page[limit-1]['id'] if len(page)>limit else None,
                'switch':switch_evidence(session,room),'notice':NOTICE}

    def assign(db,room,ids,actor,replace=False,method='manual'):
        if room.archived:
            raise HTTPException(409, 'Phòng đã lưu trữ; mở lại trước khi gán thiết bị')
        assets = db.scalars(select(InventoryAsset).where(InventoryAsset.id.in_(ids)).order_by(InventoryAsset.id).with_for_update()).all()
        if len(assets) != len(ids):
            raise HTTPException(404, 'Có thiết bị không còn trong Kiểm kê thiết bị; lô chưa được lưu')
        existing = {m.asset_id:m for m in db.scalars(select(LabMembership).where(LabMembership.asset_id.in_(ids)))}
        if not replace and any(m.room_id != room.id for m in existing.values()):
            raise HTTPException(409,'Có thiết bị thuộc phòng khác; cần xác nhận chuyển phòng')
        total = db.scalar(select(func.count()).select_from(LabMembership).where(LabMembership.room_id == room.id))
        if total + sum(1 for aid in ids if aid not in existing or existing[aid].room_id != room.id) > 1000:
            raise HTTPException(409,'Mỗi phòng hỗ trợ tối đa 1000 thiết bị')
        for aid in ids:
            member = existing.get(aid)
            if member and member.room_id == room.id:
                continue
            previous = member.room_id if member else None
            if not member:
                member = LabMembership(asset_id=aid)
                db.add(member)
            member.room_id, member.assigned_by, member.assigned_at, member.method = room.id, actor, utcnow(), method
            audit(db,actor,'lab.asset.assign',room.id,{'asset_id':aid,'previous_room_id':previous,'method':method})

    @app.post('/api/v2/lab/rooms/{rid}/assignments')
    def assignments(rid:int,data:AssignmentInput,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session)
        assign(session,room_or_404(session,rid),data.asset_ids,actor,data.replace_existing)
        session.commit()
        return {'assigned':len(data.asset_ids)}

    @app.post('/api/v2/lab/rooms/{rid}/unassignments')
    def unassignments(rid:int,data:AssignmentInput,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session)
        room_or_404(session,rid)
        members=session.scalars(select(LabMembership).where(LabMembership.room_id==rid,LabMembership.asset_id.in_(data.asset_ids))).all()
        if len(members)!=len(data.asset_ids):
            raise HTTPException(409,'Danh sách phòng đã thay đổi; tải lại trước khi bỏ gán')
        for member in members:
            audit(session,actor,'lab.asset.unassign',rid,{'asset_id':member.asset_id})
            session.delete(member)
        session.commit()
        return {'unassigned':len(members)}

    @app.get('/api/v2/lab/suggestions')
    def suggestions(limit:int=Query(100,ge=1,le=200),after_id:int=Query(0,ge=0),
                    session=Depends(get_session),actor=Depends(viewer)):
        rooms = session.scalars(select(LabRoom).where(LabRoom.archived.is_(False)).order_by(LabRoom.id)).all()
        assets = session.scalars(select(InventoryAsset).where(InventoryAsset.id>after_id).order_by(InventoryAsset.id).limit(limit+1)).all()
        members={m.asset_id:m for m in session.scalars(select(LabMembership).where(LabMembership.asset_id.in_([a.id for a in assets])))}
        items=[suggestion_for(session,a,rooms,members.get(a.id)) for a in assets[:limit]]
        return {'suggestions':[i for i in items if i and (i['ambiguous'] or i['current_room_id']!=i['room_ids'][0])],
                'next_after_id':assets[limit-1].id if len(assets)>limit else None,'notice':NOTICE}

    @app.post('/api/v2/lab/rooms/{rid}/suggestions/confirm')
    def confirm_suggestions(rid:int,data:SuggestionInput,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session)
        room = room_or_404(session,rid)
        rooms = session.scalars(select(LabRoom).order_by(LabRoom.id)).all()
        ids=[i.asset_id for i in data.items]
        if len(set(ids))!=len(ids):
            raise HTTPException(422,'Thiết bị bị trùng trong lô')
        for item in data.items:
            asset=session.get(InventoryAsset,item.asset_id)
            suggestion=suggestion_for(session,asset,rooms,session.get(LabMembership,item.asset_id)) if asset else None
            if not suggestion or suggestion['ambiguous'] or suggestion['room_ids']!=[rid] or suggestion['digest']!=item.digest:
                raise HTTPException(409,'Bằng chứng hoặc cấu hình phòng đã đổi, đã cũ hoặc mơ hồ; tải lại đề xuất')
        assign(session,room,ids,actor,data.replace_existing,'suggestion')
        session.commit()
        return {'assigned':len(ids),'confirmed':True}

    @app.post('/api/v2/inventory/{aid}/identity/confirm')
    def confirm_identity(aid:int,data:IdentityConfirmation,session=Depends(get_session),actor=Depends(admin)):
        lock_discovery(session)
        asset=session.get(InventoryAsset,aid)
        if not asset or not asset.monitoring_device_id:
            raise HTTPException(404,'Thiết bị chưa đăng ký giám sát')
        device=session.scalar(select(Device).where(Device.id==asset.monitoring_device_id).with_for_update())
        if not device or device.identity_revision!=data.expected_revision:
            raise HTTPException(409,'Phiên bản định danh đã thay đổi; tải lại trước khi xác nhận')
        latest=asset.latest
        if data.ip!=latest.get('ip') or latest.get('conflict') or not fresh(latest.get('ip_observed_at')) or (asset.mac and not latest.get('ip_mac_binding_current')):
            raise HTTPException(409,'Cần bằng chứng IP/MAC mới, không xung đột, trước khi xác nhận')
        scope=session.get(DiscoveryScope,asset.scope_id)
        try:
            network=validate_network(scope.cidr)
            if ipaddress.ip_address(data.ip) not in network:
                raise ValueError('outside scope')
        except ValueError:
            raise HTTPException(403,'IP không nằm trong phạm vi mạng hiện được phép') from None
        if session.scalar(select(Device.id).where(Device.id!=device.id,Device.host==data.ip,Device.target_scope=='network')):
            raise HTTPException(409,'IP đang được dùng bởi mục tiêu giám sát khác')
        duplicates=session.scalars(select(InventoryAsset).where(InventoryAsset.id!=aid,
            InventoryAsset.latest['ip'].as_string()==data.ip)).all()
        if any(a.mac and asset.mac and a.mac!=asset.mac for a in duplicates):
            raise HTTPException(409,'IP vẫn có bằng chứng MAC khác; cần giải quyết xung đột trước')
        before=device.host
        device.host=data.ip
        device.identity_blocked=False
        device.identity_revision+=1
        device.identity_changed_at=utcnow()
        device.status='unknown'
        device.next_check_at=None
        session.add(AuditLog(actor=actor,action='identity.confirm',object_type='device',object_id=device.id,
            detail={'asset_id':aid,'old_host':before,'host':device.host,'revision':device.identity_revision,'confirmed':True}))
        session.commit()
        return {'device_id':device.id,'identity_revision':device.identity_revision,'host':device.host,'status':device.status}
