"""At-least-once Telegram delivery. Never logs credentials or raw responses."""
import asyncio
import html
import logging
import os
from datetime import timedelta
import httpx
from sqlalchemy import or_, select
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import CheckResult, Device, Incident, Notification, utcnow
from services.monitoring.operations import telegram_settings
from shared.target_classification import CATEGORY_LABELS, KIND_LABELS

logger = logging.getLogger("netops.notify")

_ERROR_LABELS = {
    "TCP_UNAVAILABLE": "Không kết nối được TCP (TCP_UNAVAILABLE)",
    "ICMP_UNREACHABLE": "Không phản hồi ICMP (ICMP_UNREACHABLE)",
    "TLS_CERT_INVALID": "Chứng chỉ TLS không hợp lệ (TLS_CERT_INVALID)",
    "INVALID_HTTP_RESPONSE": "Phản hồi HTTP không hợp lệ (INVALID_HTTP_RESPONSE)",
    "TIMEOUT": "Quá thời gian chờ (TIMEOUT)",
    "NETWORK_ERROR": "Lỗi kết nối mạng (NETWORK_ERROR)",
    "DNS_NAME_INVALID": "Tên miền DNS không hợp lệ (DNS_NAME_INVALID)",
    "DNS_INVALID_RESPONSE": "Phản hồi DNS không hợp lệ (DNS_INVALID_RESPONSE)",
    "DNS_NO_ANSWER": "DNS không trả về bản ghi (DNS_NO_ANSWER)",
}


def _default_client() -> httpx.AsyncClient:
    """Build an AsyncClient that avoids hanging on unreachable IPv6 Telegram endpoints."""
    kwargs: dict = {"timeout": 10.0, "trust_env": False}
    # httpx INFO logs include Telegram's credential-bearing request URL.
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    if os.environ.get("TELEGRAM_FORCE_IPV4", "1") != "0":
        kwargs["transport"] = httpx.AsyncHTTPTransport(local_address="0.0.0.0")
    return httpx.AsyncClient(**kwargs)


def _latest_failed_check(session, incident: Incident) -> CheckResult | None:
    """Fetch the failed check associated with opening the incident (or latest failure fallback)."""
    check = session.scalar(
        select(CheckResult)
        .where(
            CheckResult.device_id == incident.device_id,
            CheckResult.ok.is_(False),
            CheckResult.checked_at <= incident.opened_at,
        )
        .order_by(CheckResult.id.desc())
        .limit(1)
    )
    if check is not None:
        return check
    return session.scalar(
        select(CheckResult)
        .where(CheckResult.device_id == incident.device_id, CheckResult.ok.is_(False))
        .order_by(CheckResult.id.desc())
        .limit(1)
    )


def _format_error(check: CheckResult | None, incident: Incident) -> str:
    """Format measured failure cause without inventing unmeasured details."""
    if check is not None:
        if check.http_status is not None and (check.error_code == "HTTP_STATUS" or check.http_status >= 400):
            return f"HTTP {check.http_status}"
        if check.error_code:
            return _ERROR_LABELS.get(check.error_code, check.error_code)
    if incident.summary and ": " in incident.summary:
        code = incident.summary.split(": ", 1)[1].strip()
        return _ERROR_LABELS.get(code, code)
    return "Không xác định"


def format_notification_text(session, note: Notification, incident: Incident, device: Device) -> str:
    """Render Telegram HTML alert text from measured incident/check state."""
    name = html.escape(device.name)
    classification = html.escape(f"Phân hệ: {CATEGORY_LABELS[device.target_category]} · {KIND_LABELS[device.target_kind]}")
    measurement = f"Phép đo: {device.service_type.upper()}{':' + str(device.port) if device.port else ''}"
    snmp_source = (incident.source or 'availability').startswith('snmp')
    if snmp_source:
        measurement = 'Phép đo: SNMP' + (f" · ifIndex {incident.source.rsplit(':',1)[1]}" if incident.source.startswith('snmp:if:') else '')
    if note.event == "opened":
        error_text = html.escape(incident.summary if snmp_source else _format_error(_latest_failed_check(session, incident), incident))
        failures = max(incident.failure_count, 1)
        return "\n".join([
            "🔴 <b>PHÁT HIỆN SỰ CỐ</b>",
            f"Thiết bị: {name}",
            classification,
            measurement,
            "Trạng thái: Phép đo không đạt",
            f"Lỗi: {error_text}",
            f"Kiểm tra thất bại: {failures} lần liên tiếp",
            "Vui lòng kiểm tra hệ thống.",
        ])
    if note.event == "recovered":
        recoveries = max(incident.recovery_count, 1)
        return "\n".join([
            "🟢 <b>DỊCH VỤ ĐÃ PHỤC HỒI</b>",
            f"Thiết bị: {name}",
            classification,
            measurement,
            "Trạng thái: Phép đo đã đạt trở lại",
            f"Kiểm tra thành công: {recoveries} lần liên tiếp",
        ])
    return f"NetOps {html.escape(note.event)}: {name} ({html.escape(device.host)}), incident #{incident.id}"


async def send_pending(sessions, client: httpx.AsyncClient | None = None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        return 0
    own_client = client is None
    client = client or _default_client()
    sent = 0
    try:
        for _ in range(20):
            with sessions() as session:
                settings = telegram_settings(session)
                if not settings['enabled'] or not settings['chat_ids']:
                    break
                note = session.scalar(select(Notification).where(
                    Notification.status.in_(['pending', 'failed']), Notification.attempts < 8,
                    or_(Notification.next_attempt_at.is_(None), Notification.next_attempt_at <= utcnow()))
                    .order_by(Notification.id).limit(1).with_for_update(skip_locked=True))
                if note is None:
                    break
                incident = session.get(Incident, note.incident_id)
                device = session.get(Device, incident.device_id)
                text = format_notification_text(session, note, incident, device)
                note.attempts += 1
                deliveries = dict(note.deliveries or {chat: 'pending' for chat in settings['chat_ids']})
                delay = min(30 * 2 ** (note.attempts - 1), 3600)
                for chat_id, delivered in list(deliveries.items()):
                    if delivered == 'sent':
                        continue
                    try:
                        response = await client.post(
                            f"https://api.telegram.org/bot{token}/sendMessage",
                            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
                        )
                        if response.status_code == 429:
                            retry_after = response.json().get('parameters', {}).get('retry_after', 0)
                            if isinstance(retry_after, int):
                                delay = max(delay, min(max(retry_after, 0), 86400))
                        response.raise_for_status()
                        if response.json().get('ok') is not True:
                            raise ValueError('Telegram rejected message')
                        deliveries[chat_id] = 'sent'
                    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
                        deliveries[chat_id] = 'failed'
                        logger.warning('Telegram delivery failed for notification %s', note.id)
                note.deliveries = deliveries
                if all(value == 'sent' for value in deliveries.values()):
                    note.status = "sent"
                    note.sent_at = utcnow()
                    note.last_error = None
                    note.next_attempt_at = None
                    sent += 1
                else:
                    note.status = "failed"
                    note.last_error = "DELIVERY_FAILED"
                    note.next_attempt_at = utcnow() + timedelta(seconds=delay) if note.attempts < 8 else None
                session.commit()
    finally:
        if own_client:
            await client.aclose()
    return sent


async def run_forever():
    sessions = make_session_factory(make_engine())
    while True:
        await send_pending(sessions)
        await asyncio.sleep(10)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_forever())
