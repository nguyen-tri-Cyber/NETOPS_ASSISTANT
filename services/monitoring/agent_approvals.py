"""Human-only approval controller. MCP may propose; it cannot approve or execute."""
import hashlib
import inspect
import json
import os
from pathlib import Path
import secrets
from datetime import timedelta
from uuid import uuid4

from fastapi import Depends, Header, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy import select, update

from services.monitoring.agent_contracts import ActionRequest, ApprovalInput, ACTIONS
from services.monitoring.admin_mcp import redact
from services.monitoring.auth import verify_password, UserInput
from services.monitoring.models import (AgentProposal, Device, Incident, Notification,
    RuntimeSetting, ApiUser, AuditLog, utcnow, utc_timestamp)
from services.monitoring.operations import telegram_settings
from services.monitoring.rate_limit import consume
from services.monitoring.schemas import DeviceInput


def action_catalog():
    return {'approval_required':True,'expires_in_seconds':600,
        'approval_location':'Portal NETOPS_ASSISTANT -> Cài đặt -> Phê duyệt AI',
        'actions':{name:{'label':spec[3],'requires_target_id':bool(spec[2]),
            'parameters_schema':spec[1].model_json_schema(),
            'human_password_input':name=='user.create'} for name,spec in ACTIONS.items()},
        'notice':'MCP can only propose and read status. Only a logged-in admin can approve with password and CSRF. No shell, SSH, raw SQL or host operations.'}


def snapshot_for(session, action, target_id, parameters, lock=False):
    if action=='device.create':
        if session.scalar(select(Device.id).where(Device.name==parameters['name'])):
            raise HTTPException(409,'Tên mục tiêu đã tồn tại.')
        return {'name_available':parameters['name']}
    if action=='user.create':
        if session.scalar(select(ApiUser.id).where(ApiUser.username==parameters['username'])):
            raise HTTPException(409,'Tên tài khoản đã tồn tại.')
        return {'username_available':parameters['username']}
    if action=='telegram.update':
        statement=select(RuntimeSetting).where(RuntimeSetting.key=='telegram')
        if lock: session.scalar(statement.with_for_update())
        return telegram_settings(session)
    model=Device if action.startswith('device.') else Incident if action.startswith('incident.') else Notification
    statement=select(model).where(model.id==target_id)
    if lock: statement=statement.with_for_update()
    row=session.scalar(statement.execution_options(populate_existing=True))
    if row is None: raise HTTPException(404,'Đối tượng không còn tồn tại.')
    fields=(list(DeviceInput.model_fields) if model is Device else
        ['device_id','acknowledged_at','acknowledged_by','recovered_at','severity','summary'] if model is Incident else
        ['incident_id','status','attempts','deliveries','next_attempt_at'])
    return jsonable_encoder({key:getattr(row,key) for key in fields})


def proposal_digest(row):
    document={key:getattr(row,key) for key in ('id','action','target_id','parameters','snapshot','reason')}
    document['expires_at']=utc_timestamp(row.expires_at).isoformat()
    return hashlib.sha256(json.dumps(document,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def serialize_proposal(row):
    fields=('id','action','target_id','parameters','snapshot','reason','digest','status','created_at',
            'expires_at','decided_at','decided_by','result','error')
    data={key:getattr(row,key) for key in fields}
    if row.status=='pending' and utc_timestamp(row.expires_at)<=utcnow(): data['status']='expired'
    data['label']=ACTIONS[row.action][3]
    data['review_url']=os.getenv('NETOPS_PUBLIC_URL','http://localhost:8010').rstrip('/')+'/#settings'
    return jsonable_encoder(redact(data))


def install_agent_approvals(app,get_session,admin,accounts,sessions):
    handlers={route.endpoint.__name__:route.endpoint for route in app.routes if hasattr(route,'endpoint')}

    def proposal_client(request: Request, authorization: str | None = Header(default=None)):
        path=os.getenv('AGENT_PROPOSAL_TOKEN_FILE','')
        try: required=Path(path).read_text(encoding='utf-8').strip() if path else ''
        except OSError: required=''
        if not required or not secrets.compare_digest((authorization or '').encode(),required.encode()):
            raise HTTPException(401,'Proposal capability required')
        consume(sessions,'agent:proposal-client',30)
        return 'chatgpt-mcp'

    def human_admin(request: Request, actor=Depends(admin)):
        principal=getattr(request.state,'principal',None)
        if request.headers.get('authorization') or not principal or principal.role!='admin':
            raise HTTPException(403,'Phải đăng nhập portal bằng tài khoản admin để phê duyệt.')
        return principal

    @app.get('/api/v2/agent/action-catalog')
    def catalog(client=Depends(proposal_client)):
        return action_catalog()

    @app.post('/api/v2/agent/proposals',status_code=201)
    def propose(data: ActionRequest,session=Depends(get_session),client=Depends(proposal_client)):
        row=AgentProposal(id=str(uuid4()),action=data.action,target_id=data.target_id,
            parameters=data.parameters,reason=redact(data.reason),
            snapshot=snapshot_for(session,data.action,data.target_id,data.parameters),
            created_at=utcnow(),expires_at=utcnow()+timedelta(minutes=10),status='pending')
        row.digest=proposal_digest(row)
        session.add(row)
        session.add(AuditLog(actor=client,action='agent.proposed',object_type='agent_proposal',
            detail={'proposal_id':row.id,'action':row.action,'target_id':row.target_id}))
        session.commit()
        return serialize_proposal(row)

    @app.get('/api/v2/agent/proposal-status/{proposal_id}')
    def proposal_status(proposal_id: str,session=Depends(get_session),client=Depends(proposal_client)):
        row=session.get(AgentProposal,proposal_id)
        if not row: raise HTTPException(404,'Không tìm thấy đề xuất.')
        return serialize_proposal(row)

    @app.get('/api/v2/agent/proposals')
    def list_proposals(before: str | None = None,limit: int = Query(50,ge=1,le=100),
                       session=Depends(get_session),principal=Depends(human_admin)):
        statement=select(AgentProposal)
        if before:
            previous=session.get(AgentProposal,before)
            if not previous: raise HTTPException(422,'Mốc phân trang không hợp lệ.')
            from sqlalchemy import or_,and_
            statement=statement.where(or_(AgentProposal.created_at<previous.created_at,
                and_(AgentProposal.created_at==previous.created_at,AgentProposal.id<previous.id)))
        rows=session.scalars(statement.order_by(AgentProposal.created_at.desc(),AgentProposal.id.desc()).limit(limit+1)).all()
        return {'records':[serialize_proposal(r) for r in rows[:limit]],
                'next_before':rows[limit-1].id if len(rows)>limit else None}

    def reviewed_row(proposal_id,data,session,principal):
        consume(sessions,'agent:approval:'+principal.username,10)
        user=session.scalar(select(ApiUser).where(ApiUser.username==principal.username))
        if not user or not user.enabled or user.role!='admin' or not verify_password(data.password,user.password_hash):
            raise HTTPException(403,'Mật khẩu xác nhận không đúng.')
        row=session.scalar(select(AgentProposal).where(AgentProposal.id==proposal_id).with_for_update())
        if row is None: raise HTTPException(404,'Không tìm thấy đề xuất.')
        if row.status!='pending': raise HTTPException(409,'Đề xuất đã được xử lý; không được thực hiện lại.')
        if utc_timestamp(row.expires_at)<=utcnow():
            row.status='expired'; session.commit()
            raise HTTPException(409,'Đề xuất đã hết hạn. Hãy lập đề xuất mới.')
        if not secrets.compare_digest(row.digest,data.digest) or not secrets.compare_digest(row.digest,proposal_digest(row)):
            raise HTTPException(409,'Nội dung đề xuất đã thay đổi. Hãy tải lại để xem.')
        return row

    @app.post('/api/v2/agent/proposals/{proposal_id}/reject')
    def reject(proposal_id: str,data: ApprovalInput,session=Depends(get_session),principal=Depends(human_admin)):
        row=reviewed_row(proposal_id,data,session,principal)
        claimed=session.execute(update(AgentProposal).where(AgentProposal.id==row.id,AgentProposal.status=='pending')
            .values(status='rejected',decided_by=principal.username,decided_at=utcnow()))
        if claimed.rowcount!=1: raise HTTPException(409,'Đề xuất đã được xử lý.')
        session.add(AuditLog(actor=principal.username,action='agent.rejected',object_type='agent_proposal',detail={'proposal_id':row.id}))
        session.commit()
        return serialize_proposal(row)

    @app.post('/api/v2/agent/proposals/{proposal_id}/approve')
    async def approve(proposal_id: str,data: ApprovalInput,request: Request,
                      session=Depends(get_session),principal=Depends(human_admin)):
        row=reviewed_row(proposal_id,data,session,principal)
        try: current=snapshot_for(session,row.action,row.target_id,row.parameters,lock=True)
        except HTTPException:
            row.status='stale'; session.commit()
            raise HTTPException(409,'Đối tượng đã thay đổi. Hãy lập đề xuất mới.') from None
        if current!=row.snapshot:
            row.status='stale'; session.commit()
            raise HTTPException(409,'Cấu hình đã thay đổi sau khi lập đề xuất. Hãy lập đề xuất mới.')
        name,model,target,_=ACTIONS[row.action]
        kwargs={'session':session,'actor':principal.username}
        if model.model_fields:
            try:
                kwargs['data']=(UserInput(**row.parameters,password=data.new_user_password) if row.action=='user.create'
                                else model.model_validate(row.parameters))
            except ValidationError:
                raise HTTPException(422,'Thông tin chưa hợp lệ. Nếu tạo tài khoản, nhập mật khẩu mới tối thiểu 12 ký tự.') from None
        if target: kwargs[target]=row.target_id
        handler=handlers[name]
        if 'request' in inspect.signature(handler).parameters: kwargs['request']=request
        claimed=session.execute(update(AgentProposal).where(AgentProposal.id==row.id,AgentProposal.status=='pending')
            .values(status='executing',decided_by=principal.username,decided_at=utcnow()))
        if claimed.rowcount!=1: raise HTTPException(409,'Đề xuất đã được xử lý.')
        session.add(AuditLog(actor=principal.username,action='agent.approved',object_type='agent_proposal',
            detail={'proposal_id':row.id,'action':row.action,'target_id':row.target_id,'digest':row.digest}))
        # Persist the one-use claim BEFORE invoking anything that can have effects.
        # If the process dies, executing is uncertain and must never be replayed.
        session.commit()
        # Committing the claim releases target locks. Reacquire and revalidate the
        # target in the actual business transaction before using existing handlers.
        session.expire_all()
        try: execution_snapshot=snapshot_for(session,row.action,row.target_id,row.parameters,lock=True)
        except HTTPException: execution_snapshot=None
        if execution_snapshot!=row.snapshot or utc_timestamp(row.expires_at)<=utcnow():
            row.status='stale'; session.commit()
            raise HTTPException(409,'Mục tiêu hoặc thời hạn đã thay đổi trước thực hiện. Hãy lập đề xuất mới.')
        try:
            output=handler(**kwargs)
            if inspect.isawaitable(output): output=await output
            row.status='succeeded'; row.result=jsonable_encoder(redact({'response':output}))
            session.add(row)
            session.add(AuditLog(actor=principal.username,action='agent.succeeded',object_type='agent_proposal',detail={'proposal_id':row.id}))
            session.commit()
        except Exception as error:
            session.rollback()
            row=session.get(AgentProposal,proposal_id)
            row.status='failed'; row.decided_by=principal.username; row.decided_at=utcnow()
            row.error=redact(str(error.detail) if isinstance(error,HTTPException) else 'Thao tác chưa hoàn tất. Kiểm tra audit và trạng thái đối tượng trước khi lập lại.')[:500]
            session.add(AuditLog(actor=principal.username,action='agent.failed',object_type='agent_proposal',detail={'proposal_id':row.id,'action':row.action}))
            session.commit()
        return serialize_proposal(row)
