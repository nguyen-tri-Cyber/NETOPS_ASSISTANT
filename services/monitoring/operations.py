"""Administrative notification settings and audited, explicit retries."""
import os
import re

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select

from services.monitoring.models import AuditLog, CheckResult, Device, Notification, RuntimeSetting, utcnow, utc_timestamp
from shared.target_classification import TargetCategory
from shared.timestamps import utc_iso


class TelegramSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    chat_ids: list[str] = Field(max_length=20)
    enabled: bool = True

    @field_validator('chat_ids')
    @classmethod
    def validate_ids(cls, values):
        if any(not re.fullmatch(r'-?[0-9]{1,20}|@[a-zA-Z][a-zA-Z0-9_]{4,31}', x) for x in values):
            raise ValueError('Chat ID hoặc tên kênh Telegram không hợp lệ.')
        return list(dict.fromkeys(values))


def telegram_settings(session):
    row = session.get(RuntimeSetting, 'telegram')
    if row:
        return row.value
    ids = os.getenv('TELEGRAM_CHAT_IDS', '') or os.getenv('TELEGRAM_CHAT_ID', '')
    return {'enabled': True, 'chat_ids': list(dict.fromkeys(x.strip() for x in ids.split(',') if x.strip()))}


def install_operations(app, get_session, admin, operator, viewer):
    @app.get('/api/v2/operations/freshness')
    def measurement_freshness(target_category: TargetCategory | None = None,
                              session=Depends(get_session), actor=Depends(viewer)):
        now = utcnow()
        latest = select(CheckResult.checked_at).where(
            CheckResult.device_id == Device.id, CheckResult.identity_revision == Device.identity_revision,
            CheckResult.target_host == Device.host, CheckResult.checked_at <= now,
            or_(Device.identity_changed_at.is_(None), CheckResult.checked_at >= Device.identity_changed_at),
        ).order_by(CheckResult.checked_at.desc()).limit(1).scalar_subquery()
        devices = select(Device.id, Device.name, Device.interval_seconds, Device.created_at,
                         Device.identity_changed_at, latest).where(
            Device.enabled.is_(True), Device.authorized.is_(True), Device.identity_blocked.is_(False),
        ).order_by(Device.id)
        if target_category:
            devices = devices.where(Device.target_category == target_category)
        report = {'observed_at': utc_iso(now), 'monitored': 0, 'fresh': 0, 'awaiting': 0,
                  'overdue': 0, 'overdue_targets': []}
        for device_id, name, interval, created, identity_changed, checked in session.execute(devices):
            report['monitored'] += 1
            age_limit = max(180, 3 * interval)
            reference = utc_timestamp(checked or identity_changed or created)
            if (now - reference).total_seconds() <= age_limit:
                report['fresh' if checked is not None else 'awaiting'] += 1
                continue
            report['overdue'] += 1
            if len(report['overdue_targets']) < 5:
                report['overdue_targets'].append({
                    'device_id': device_id, 'name': name, 'last_checked_at': utc_iso(checked),
                    'overdue_after_seconds': age_limit,
                })
        return report

    @app.get('/api/v2/settings/telegram')
    def read_settings(session=Depends(get_session), actor=Depends(admin)):
        return {**telegram_settings(session), 'token_configured': bool(os.getenv('TELEGRAM_BOT_TOKEN'))}

    @app.put('/api/v2/settings/telegram')
    def update_settings(data: TelegramSettings, session=Depends(get_session), actor=Depends(admin)):
        row = session.get(RuntimeSetting, 'telegram')
        if not row:
            row = RuntimeSetting(key='telegram')
            session.add(row)
        row.value = data.model_dump()
        session.add(AuditLog(actor=actor, action='telegram.settings', object_type='settings',
                             detail={'enabled': data.enabled, 'recipient_count': len(data.chat_ids)}))
        session.commit()
        return {**row.value, 'token_configured': bool(os.getenv('TELEGRAM_BOT_TOKEN'))}

    @app.post('/api/v2/notifications/{notification_id}/retry')
    def retry(notification_id: int, session=Depends(get_session), actor=Depends(operator)):
        note = session.scalar(select(Notification).where(Notification.id == notification_id).with_for_update())
        if not note:
            raise HTTPException(404, 'Notification not found')
        if note.status != 'failed':
            raise HTTPException(409, 'Chỉ gửi lại thông báo đã thất bại.')
        note.status, note.attempts, note.next_attempt_at, note.last_error = 'pending', 0, None, None
        session.add(AuditLog(actor=actor, action='notification.retry', object_type='notification',
                             object_id=note.id, detail={}))
        session.commit()
        return {'id': note.id, 'status': note.status}
