import logging
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Session, select

from app.db.models import Account, AccountMode, Email

logger = logging.getLogger(__name__)

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/contacts.readonly",
]

# Server-side Gmail query to pre-filter the shared/notify-only inbox.
# Only emails matching this pattern are fetched — nothing else enters the DB.
BILL_PREFETCH_QUERY = (
    "subject:(bill OR invoice OR statement OR \"payment due\" OR \"amount due\" OR autopay)"
    " OR from:(billing OR statements OR noreply@)"
)


def get_gmail_service(account: Account):
    """Build and return an authenticated Gmail API service for the given account.

    TODO: load stored OAuth token from account.oauth_token, refresh if expired,
    and return a googleapiclient.discovery Resource.
    """
    raise NotImplementedError


def fetch_new_emails(account: Account, session: Session) -> list[Email]:
    """Fetch emails received since account.last_synced_at and persist them.

    For notify_only accounts the Gmail API call uses BILL_PREFETCH_QUERY so
    non-bill emails are never ingested into the local database.
    Returns the list of newly persisted Email rows.
    """
    raise NotImplementedError


def apply_gmail_label(account: Account, message_id: str, label_name: str) -> None:
    """Apply a label to a Gmail message, creating the label if it does not exist."""
    raise NotImplementedError


def archive_message(account: Account, message_id: str) -> None:
    """Remove INBOX label (archive) without trashing."""
    raise NotImplementedError


def trash_message(account: Account, message_id: str) -> None:
    """Move a message to Gmail Trash."""
    raise NotImplementedError


def mark_message_read(account: Account, message_id: str) -> None:
    """Remove the UNREAD label from a message."""
    raise NotImplementedError


def untrash_message(account: Account, message_id: str) -> None:
    """Restore a message from Gmail Trash (used for undo within 14-day window)."""
    raise NotImplementedError


def get_contacts(account: Account) -> set[str]:
    """Return a set of email addresses from the user's Google Contacts.

    Used by Tier 1 rules to detect known personal correspondents.
    """
    raise NotImplementedError
