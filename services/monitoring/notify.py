"""At-least-once Telegram delivery. Never logs credentials or raw responses."""
import asyncio
import logging
import os
import httpx
from sqlalchemy import select
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import Incident, Notification, Device, utcnow

logger = logging.getLogger("netops.notify")


async def send_pending(sessions, client: httpx.AsyncClient | None = None):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return 0
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=5.0, trust_env=False)
    sent = 0
    try:
        with sessions() as session:
            rows = session.scalars(select(Notification).where(Notification.status.in_(["pending", "failed"]),
                                                              Notification.attempts < 3)
                                   .order_by(Notification.id).limit(20).with_for_update(skip_locked=True)).all()
            for note in rows:
                incident = session.get(Incident, note.incident_id)
                device = session.get(Device, incident.device_id)
                text = f"NetOps {note.event}: {device.name} ({device.host}), incident #{incident.id}, severity {incident.severity}"
                note.attempts += 1
                try:
                    response = await client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                                 json={"chat_id": chat_id, "text": text})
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
