import logging
from sqlmodel import Session, select

from app.db.models import (
    Email, Feedback, SenderPolicy, DecisionLog, Category,
)

logger = logging.getLogger(__name__)

# After this many user corrections pointing the same way, promote the sender
# to a Tier 1 rule automatically.
PROMOTION_THRESHOLD = 3


def record_feedback(
    email_id: str,
    decision_log_id: str,
    user_decision: str,          # "correct" | "incorrect"
    correction_category: str | None,
    session: Session,
) -> None:
    """Persist user feedback and trigger policy updates if threshold is reached."""
    email = session.get(Email, email_id)
    if not email:
        logger.warning("record_feedback: email %s not found", email_id)
        return

    fb = Feedback(
        email_id=email_id,
        decision_log_id=decision_log_id,
        user_decision=user_decision,
        correction_category=correction_category,
    )
    session.add(fb)
    session.commit()

    if user_decision == "incorrect" and correction_category:
        _update_sender_policy(email, correction_category, session)


def _update_sender_policy(
    email: Email, correction_category: str, session: Session
) -> None:
    """Increment correction count for this sender. Promote to Tier 1 if threshold met."""
    policy = session.exec(
        select(SenderPolicy).where(
            SenderPolicy.account_id == email.account_id,
            SenderPolicy.sender_pattern == email.sender_email,
        )
    ).first()

    if not policy:
        policy = SenderPolicy(
            account_id=email.account_id,
            sender_pattern=email.sender_email,
            category_override=correction_category,
            confirmed_count=1,
        )
        session.add(policy)
    else:
        policy.category_override = correction_category
        policy.confirmed_count += 1

    if policy.confirmed_count >= PROMOTION_THRESHOLD and not policy.is_tier1_rule:
        policy.is_tier1_rule = True
        logger.info(
            "Sender %s promoted to Tier 1 rule with category %s",
            email.sender_email,
            correction_category,
        )

    session.commit()
