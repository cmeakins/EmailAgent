import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Session

from app.db.models import (
    Account, AccountMode, Email, EmailAction, DecisionLog,
    ActionType, Category,
)
from app.classification.local_llm import ClassificationResult

logger = logging.getLogger(__name__)

# Actions that can be reversed within the 14-day window.
REVERSIBLE_ACTIONS = {ActionType.ARCHIVE, ActionType.TRASH, ActionType.MARK_READ}


class ActionEngine:
    def __init__(self, account: Account, session: Session):
        self.account = account
        self.session = session

    def execute(
        self,
        email: Email,
        action: str,
        rules_fired: list[str],
        tier2_output: Optional[ClassificationResult] = None,
        tier3_output: Optional[ClassificationResult] = None,
    ) -> None:
        """Determine final action, enforce per-account mode, execute, and log."""

        # notify_only accounts may never be modified
        if self.account.mode == AccountMode.NOTIFY_ONLY:
            action = ActionType.ESCALATE_TO_USER

        # OPPORTUNITY emails are never auto-trashed regardless of what rules say
        final_category = (
            tier3_output.category if tier3_output
            else (tier2_output.category if tier2_output else None)
        )
        if final_category == Category.OPPORTUNITY and action == ActionType.TRASH:
            logger.warning(
                "Overriding TRASH for OPPORTUNITY email %s — escalating instead", email.id
            )
            action = ActionType.ESCALATE_TO_USER

        self._write_gmail(email, action)
        self._log_decision(email, action, rules_fired, tier2_output, tier3_output)

    def undo(self, decision_log_id: str) -> bool:
        """Attempt to undo an agent action using its undo_token. Returns True on success."""
        from app.ingestion.gmail import untrash_message, archive_message

        log = self.session.get(DecisionLog, decision_log_id)
        if not log or not log.undo_token:
            return False

        try:
            parts = log.undo_token.split(":")
            undo_type, message_id = parts[0], parts[1]

            if undo_type == "untrash":
                untrash_message(self.account, message_id)
            elif undo_type == "rearchive":
                archive_message(self.account, message_id)

            self.session.delete(log)
            self.session.commit()
            return True
        except Exception:
            logger.exception("Undo failed for decision log %s", decision_log_id)
            return False

    # ── Private ───────────────────────────────────────────────────────────────

    def _write_gmail(self, email: Email, action: str) -> None:
        from app.ingestion import gmail

        if action == ActionType.TRASH:
            gmail.trash_message(self.account, email.message_id)
        elif action == ActionType.ARCHIVE:
            gmail.archive_message(self.account, email.message_id)
        elif action == ActionType.MARK_READ:
            gmail.mark_message_read(self.account, email.message_id)
        elif action == ActionType.LABEL:
            gmail.apply_gmail_label(self.account, email.message_id, "EIA/Processed")
        elif action in (ActionType.ESCALATE_TO_USER, ActionType.NO_ACTION):
            pass  # no Gmail write
        elif action == ActionType.EXTRACT_JOBS:
            pass  # handled by the job extraction pipeline separately

    def _log_decision(
        self,
        email: Email,
        action: str,
        rules_fired: list[str],
        tier2: Optional[ClassificationResult],
        tier3: Optional[ClassificationResult],
    ) -> None:
        undo_token = None
        if action in REVERSIBLE_ACTIONS:
            undo_type = "untrash" if action == ActionType.TRASH else "rearchive"
            undo_token = f"{undo_type}:{email.message_id}"

        log = DecisionLog(
            email_id=email.id,
            account_id=self.account.id,
            rules_fired=json.dumps(rules_fired),
            tier2_output=json.dumps({
                "category": tier2.category,
                "confidence": tier2.confidence,
                "reasoning": tier2.reasoning,
                "source": tier2.source,
            }) if tier2 else None,
            tier3_output=json.dumps({
                "category": tier3.category,
                "confidence": tier3.confidence,
                "reasoning": tier3.reasoning,
                "source": tier3.source,
            }) if tier3 else None,
            final_action=action,
            undo_token=undo_token,
        )

        email_action = EmailAction(
            email_id=email.id,
            suggested_action=action,
            actual_action=action,
            executed_by="system",
        )

        self.session.add(log)
        self.session.add(email_action)
        self.session.commit()
