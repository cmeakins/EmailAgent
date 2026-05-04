import re
import logging
from dataclasses import dataclass, field
from typing import Optional
from sqlmodel import Session, select

from app.db.models import Account, Email, SenderPolicy, Category, ActionType

logger = logging.getLogger(__name__)

# ─── Default Tier 1 rule definitions ──────────────────────────────────────────
# These ship with the system. The user can extend them via the dashboard's
# Sender Rules view, which writes to the sender_policies table.

OPPORTUNITY_SENDER_DOMAINS: set[str] = {
    # Contract / signing
    "docusign.net", "hellosign.com", "pandadoc.com", "dropboxsign.com",
    # Payments
    "stripe.com", "paypal.com", "wise.com", "square.com", "mercury.com",
    # ATS / recruiting platforms
    "lever.co", "greenhouse.io", "myworkdayjobs.com", "breezy.hr",
    "ashbyhq.com", "rippling.com", "icims.com",
}

OPPORTUNITY_SUBJECT_PATTERN = re.compile(
    r"\b(interview|availability|schedule a call|next steps|offer letter|"
    r"contract|rate|proposal|freelance|project|role|position)\b",
    re.IGNORECASE,
)

LINKEDIN_REAL_OUTREACH_PATTERN = re.compile(
    r"(InMail|sent you a message|wants to connect)",
    re.IGNORECASE,
)

NOISE_SENDER_DOMAINS: set[str] = {
    "facebookmail.com", "notifications.instagram.com", "mail.x.com",
    "twitter.com", "tiktok.com",
}

JOB_DIGEST_SUBJECT_PATTERN = re.compile(
    r"(job.alert|jobs.you.may.like|job.recommendation|jobalert|"
    r"new jobs matching|jobs that may interest)",
    re.IGNORECASE,
)

BILL_SUBJECT_PATTERN = re.compile(
    r"\b(bill|payment due|invoice|statement|amount due|auto.?pay|minimum payment)\b",
    re.IGNORECASE,
)


# ─── Result types ─────────────────────────────────────────────────────────────

@dataclass
class RuleResult:
    matched: bool = False
    rule_name: Optional[str] = None
    category: Optional[str] = None
    action: str = ActionType.NO_ACTION
    noise_match: Optional[str] = None  # category if a noise rule matched


# ─── Engine ───────────────────────────────────────────────────────────────────

class RulesEngine:
    def __init__(self, account: Account, session: Session):
        self.account = account
        self.session = session
        self._contacts: Optional[set[str]] = None
        self._sender_policies: Optional[list[SenderPolicy]] = None

    def evaluate(self, email: Email) -> RuleResult:
        """Run all Tier 1 rules against an email. Returns on first match."""

        # Check user-defined sender policies first (highest priority)
        policy = self._match_sender_policy(email.sender_email)
        if policy and policy.category_override:
            return RuleResult(
                matched=True,
                rule_name=f"sender_policy:{policy.sender_pattern}",
                category=policy.category_override,
                action=self._action_for_category(policy.category_override),
            )

        # Opportunity rules
        result = self._check_opportunity(email)
        if result.matched:
            return result

        # Bill rules (relevant for all accounts but required for notify_only)
        result = self._check_bill(email)
        if result.matched:
            return result

        # Noise rules
        result = self._check_noise(email)
        if result.matched:
            return result

        return RuleResult(matched=False)

    # ── Opportunity ───────────────────────────────────────────────────────────

    def _check_opportunity(self, email: Email) -> RuleResult:
        sender_domain = self._extract_domain(email.sender_email)

        if "text/calendar" in (email.body_snippet or "") or email.has_attachment:
            # ICS attachment check is done at ingestion time; treat has_attachment
            # as a signal here and let the LLM confirm. Opportunity candidate.
            pass

        if sender_domain in OPPORTUNITY_SENDER_DOMAINS:
            return RuleResult(
                matched=True,
                rule_name=f"opportunity_domain:{sender_domain}",
                category=Category.OPPORTUNITY,
                action=ActionType.ESCALATE_TO_USER,
            )

        if sender_domain == "linkedin.com":
            if LINKEDIN_REAL_OUTREACH_PATTERN.search(email.subject):
                return RuleResult(
                    matched=True,
                    rule_name="linkedin_real_outreach",
                    category=Category.OPPORTUNITY,
                    action=ActionType.ESCALATE_TO_USER,
                )

        if self._is_reply_to_user_thread(email):
            return RuleResult(
                matched=True,
                rule_name="reply_to_user_thread",
                category=Category.OPPORTUNITY,
                action=ActionType.ESCALATE_TO_USER,
            )

        if self._is_known_contact(email.sender_email):
            return RuleResult(
                matched=True,
                rule_name="known_contact",
                category=Category.IMPORTANT,
                action=ActionType.ESCALATE_TO_USER,
            )

        if (
            OPPORTUNITY_SUBJECT_PATTERN.search(email.subject)
            and sender_domain not in NOISE_SENDER_DOMAINS
        ):
            return RuleResult(
                matched=True,
                rule_name="opportunity_keyword",
                category=Category.OPPORTUNITY,
                action=ActionType.ESCALATE_TO_USER,
            )

        return RuleResult(matched=False)

    # ── Bills ─────────────────────────────────────────────────────────────────

    def _check_bill(self, email: Email) -> RuleResult:
        if BILL_SUBJECT_PATTERN.search(email.subject):
            return RuleResult(
                matched=True,
                rule_name="bill_subject_keyword",
                category=Category.BILL,
                action=ActionType.ESCALATE_TO_USER,
            )
        return RuleResult(matched=False)

    # ── Noise ─────────────────────────────────────────────────────────────────

    def _check_noise(self, email: Email) -> RuleResult:
        sender_domain = self._extract_domain(email.sender_email)

        if sender_domain in NOISE_SENDER_DOMAINS:
            return RuleResult(
                matched=True,
                rule_name=f"noise_domain:{sender_domain}",
                category=Category.JUNK,
                action=ActionType.TRASH,
                noise_match=Category.JUNK,
            )

        if JOB_DIGEST_SUBJECT_PATTERN.search(email.subject):
            action = (
                ActionType.EXTRACT_JOBS if self.account.job_hunting else ActionType.TRASH
            )
            return RuleResult(
                matched=True,
                rule_name="job_board_digest",
                category=Category.JUNK,
                action=action,
                noise_match=Category.JUNK,
            )

        return RuleResult(matched=False)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _extract_domain(self, email_address: str) -> str:
        return email_address.split("@")[-1].lower() if "@" in email_address else ""

    def _is_reply_to_user_thread(self, email: Email) -> bool:
        # TODO: check In-Reply-To / References headers against sent messages
        return False

    def _is_known_contact(self, email_address: str) -> bool:
        # TODO: load contacts from Gmail API or cached contacts table
        return False

    def _match_sender_policy(self, sender_email: str) -> Optional[SenderPolicy]:
        if self._sender_policies is None:
            self._sender_policies = self.session.exec(
                select(SenderPolicy).where(SenderPolicy.account_id == self.account.id)
            ).all()
        for policy in self._sender_policies:
            if self._pattern_matches(policy.sender_pattern, sender_email):
                return policy
        return None

    def _pattern_matches(self, pattern: str, value: str) -> bool:
        if pattern.startswith("@"):
            return value.lower().endswith(pattern.lower())
        return pattern.lower() == value.lower()

    def _action_for_category(self, category: str) -> str:
        mapping = {
            Category.OPPORTUNITY: ActionType.ESCALATE_TO_USER,
            Category.BILL: ActionType.ESCALATE_TO_USER,
            Category.IMPORTANT: ActionType.ESCALATE_TO_USER,
            Category.LOW_PRIORITY: ActionType.ARCHIVE,
            Category.JUNK: ActionType.TRASH,
        }
        return mapping.get(category, ActionType.NO_ACTION)
