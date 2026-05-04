import logging
import httpx
from datetime import datetime, timedelta, timezone

from app.config import settings

logger = logging.getLogger(__name__)

# Minimum gap between notifications to prevent alert fatigue.
COOLDOWN_MINUTES = 15
_last_sent: datetime | None = None


def notify_opportunity(subject: str, sender: str) -> None:
    """Send an SMS push via self-hosted ntfy.sh when an OPPORTUNITY email arrives.

    Does nothing if notifications are disabled or the cooldown has not elapsed.
    """
    global _last_sent

    if not settings.notifications_enabled:
        return

    now = datetime.now(timezone.utc)
    if _last_sent and (now - _last_sent) < timedelta(minutes=COOLDOWN_MINUTES):
        logger.debug("Notification suppressed — cooldown active")
        return

    if not settings.ntfy_base_url or not settings.ntfy_topic:
        logger.warning("ntfy not configured — skipping notification")
        return

    url = f"{settings.ntfy_base_url.rstrip('/')}/{settings.ntfy_topic}"
    try:
        httpx.post(
            url,
            content=f"From: {sender}\n{subject}",
            headers={
                "Title": "Opportunity Email",
                "Priority": "high",
                "Tags": "email,opportunity",
            },
            timeout=5,
        )
        _last_sent = now
        logger.info("Opportunity notification sent for: %s", subject)
    except Exception:
        logger.exception("Failed to send ntfy notification")
