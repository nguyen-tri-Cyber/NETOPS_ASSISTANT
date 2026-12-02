"""At-least-once Telegram delivery. Never logs credentials or raw responses."""
import asyncio
import html
import logging
import os
import httpx
from sqlalchemy import select
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import CheckResult, Device, Incident, Notification, utcnow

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
    if note.event == "opened":
        error_text = html.escape(_format_error(_latest_failed_check(session, incident), incident))
        failures = max(incident.failure_count, 1)
        return "\n".join([
            "🔴 <b>PHÁT HIỆN SỰ CỐ</b>",
            f"Thiết bị: {name}",
            "Trạng thái: Không khả dụng",
            f"Lỗi: {error_text}",
            f"Kiểm tra thất bại: {failures} lần liên tiếp",
            "Vui lòng kiểm tra hệ thống.",
        ])
    if note.event == "recovered":
        recoveries = max(incident.recovery_count, 1)
        return "\n".join([
            "🟢 <b>DỊCH VỤ ĐÃ PHỤC HỒI</b>",
            f"Thiết bị: {name}",
            "Trạng thái: Hoạt động bình thường",
            f"Kiểm tra thành công: {recoveries} lần liên tiếp",
        ])
    return f"NetOps {html.escape(note.event)}: {name} ({html.escape(device.host)}), incident #{incident.id}"


async def send_pending(sessions, client: httpx.AsyncClient | None = None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return 0
    own_client = client is None
    client = client or _default_client()
    sent = 0
    try:
        with sessions() as session:
            rows = session.scalars(select(Notification).where(Notification.status.in_(["pending", "failed"]),
                                                              Notification.attempts < 3)
                                   .order_by(Notification.id).limit(20).with_for_update(skip_locked=True)).all()
            for note in rows:
                incident = session.get(Incident, note.incident_id)
                device = session.get(Device, incident.device_id)
                text = format_notification_text(session, note, incident, device)
                note.attempts += 1
                try:
                    response = await client.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
                    )
                    response.raise_for_status()
                    if response.json().get("ok") is not True:
                        raise ValueError("Telegram rejected message")
                    note.status = "sent"
                    note.sent_at = utcnow()
                    note.last_error = None
                    sent += 1
                except (httpx.HTTPError, ValueError):
                    note.status = "failed"
                    note.last_error = "DELIVERY_FAILED"
                    logger.warning("Telegram delivery failed for notification %s", note.id)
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
