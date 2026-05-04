import uuid
import json
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


# ─── Enums (stored as strings) ────────────────────────────────────────────────

class AccountMode:
    MANAGED = "managed"
    NOTIFY_ONLY = "notify_only"

class Category:
    OPPORTUNITY = "OPPORTUNITY"
    BILL = "BILL"
    IMPORTANT = "IMPORTANT"
    LOW_PRIORITY = "LOW_PRIORITY"
    JUNK = "JUNK"

class ReviewState:
    AUTO = "auto"
    NEEDS_REVIEW = "needs_review"
    USER_CONFIRMED = "user_confirmed"

class ActionType:
    NO_ACTION = "NO_ACTION"
    LABEL = "LABEL"
    ARCHIVE = "ARCHIVE"
    MARK_READ = "MARK_READ"
    TRASH = "TRASH"
    ESCALATE_TO_USER = "ESCALATE_TO_USER"
    EXTRACT_JOBS = "EXTRACT_JOBS"

class JobStatus:
    NEW = "new"
    INTERESTED = "interested"
    APPLIED = "applied"
    DISMISSED = "dismissed"


# ─── Tables ───────────────────────────────────────────────────────────────────

class Account(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    email_address: str = Field(unique=True, index=True)
    display_name: str
    provider: str = "gmail"
    mode: str = AccountMode.MANAGED
    job_hunting: bool = False
    polling_interval_minutes: int = 60
    last_synced_at: Optional[datetime] = None
    oauth_token: Optional[str] = None  # encrypted at rest


class Email(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("account_id", "message_id"),)

    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", index=True)
    message_id: str = Field(index=True)
    thread_id: str
    sender_email: str = Field(index=True)
    sender_name: str = ""
    subject: str = ""
    body_snippet: str = ""  # max 500 chars
    has_attachment: bool = False
    received_at: datetime
    gmail_labels: Optional[str] = None  # json-encoded list
    category: Optional[str] = None
    review_state: str = ReviewState.AUTO

    def get_gmail_labels(self) -> list[str]:
        if not self.gmail_labels:
            return []
        return json.loads(self.gmail_labels)


class Classification(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    email_id: uuid.UUID = Field(foreign_key="email.id", index=True)
    tier1_match: Optional[str] = None       # rule name that matched, or None
    tier2_category: Optional[str] = None
    tier2_confidence: Optional[float] = None
    tier2_reasoning: Optional[str] = None
    tier3_category: Optional[str] = None    # None if Tier 3 was not called
    tier3_confidence: Optional[float] = None
    final_category: Optional[str] = None


class EmailAction(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    email_id: uuid.UUID = Field(foreign_key="email.id", index=True)
    suggested_action: str
    actual_action: str
    executed_by: str  # "system" | "user"
    executed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DecisionLog(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    email_id: uuid.UUID = Field(foreign_key="email.id", index=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", index=True)
    rules_fired: str = "[]"         # json-encoded list of rule names
    tier2_output: Optional[str] = None  # json-encoded tier 2 response
    tier3_output: Optional[str] = None  # json-encoded tier 3 response
    final_action: str
    undo_token: Optional[str] = None    # None for non-reversible actions
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    purge_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc) + timedelta(days=14)
    )

    def get_rules_fired(self) -> list[str]:
        return json.loads(self.rules_fired)

    def get_tier2_output(self) -> Optional[dict]:
        return json.loads(self.tier2_output) if self.tier2_output else None

    def get_tier3_output(self) -> Optional[dict]:
        return json.loads(self.tier3_output) if self.tier3_output else None


class SenderPolicy(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", index=True)
    sender_pattern: str = Field(index=True)  # email address or domain glob
    category_override: Optional[str] = None  # None = no override
    never_trash: bool = False
    always_archive: bool = False
    is_tier1_rule: bool = False     # promoted from user feedback
    confirmed_count: int = 0


class Job(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: uuid.UUID = Field(foreign_key="account.id", index=True)
    source_email_id: Optional[uuid.UUID] = Field(foreign_key="email.id", default=None)
    title: str
    title_normalized: str = Field(index=True)
    company: str
    company_normalized: str = Field(index=True)
    location: Optional[str] = None
    salary: Optional[str] = None
    posting_url: Optional[str] = None
    source_board: Optional[str] = None  # linkedin | indeed | glassdoor | etc.
    status: str = JobStatus.NEW
    first_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Feedback(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    email_id: uuid.UUID = Field(foreign_key="email.id", index=True)
    decision_log_id: uuid.UUID = Field(foreign_key="decisionlog.id", index=True)
    user_decision: str  # "correct" | "incorrect"
    correction_category: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
