import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def sync_all_accounts() -> None:
    """Fetch new emails for every active account and run them through the cascade."""
    from sqlmodel import Session, select
    from app.db.database import engine
    from app.db.models import Account

    with Session(engine) as session:
        accounts = session.exec(select(Account)).all()

    for account in accounts:
        try:
            sync_account(str(account.id))
        except Exception:
            logger.exception("Sync failed for account %s", account.email_address)


def sync_account(account_id: str) -> None:
    """Fetch and process new emails for a single account."""
    from sqlmodel import Session, select
    from app.db.database import engine
    from app.db.models import Account
    from app.ingestion.gmail import fetch_new_emails
    from app.rules.engine import RulesEngine
    from app.classification.local_llm import classify_with_local_llm
    from app.classification.claude import classify_with_claude
    from app.actions.engine import ActionEngine

    with Session(engine) as session:
        account = session.get(Account, account_id)
        if not account:
            logger.warning("sync_account: account %s not found", account_id)
            return

        emails = fetch_new_emails(account, session)
        rules_engine = RulesEngine(account, session)
        action_engine = ActionEngine(account, session)

        for email in emails:
            tier1 = rules_engine.evaluate(email)

            if tier1.matched:
                action_engine.execute(email, tier1.action, rules_fired=[tier1.rule_name])
                continue

            tier2 = classify_with_local_llm(email)

            needs_tier3 = (
                tier2.confidence < 0.75
                or tier2.category == "OPPORTUNITY"
                or tier1.noise_match != tier2.category
            )

            tier3 = classify_with_claude(email) if needs_tier3 else None

            final = tier3 or tier2
            action_engine.execute(
                email,
                final.suggested_action,
                rules_fired=[],
                tier2_output=tier2,
                tier3_output=tier3,
            )


def purge_expired_logs() -> None:
    """Delete decision_log entries past their purge_at date."""
    from datetime import datetime, timezone
    from sqlmodel import Session, select
    from app.db.database import engine
    from app.db.models import DecisionLog

    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        expired = session.exec(
            select(DecisionLog).where(DecisionLog.purge_at <= now)
        ).all()
        for log in expired:
            session.delete(log)
        session.commit()
    logger.info("Purged %d expired decision log entries", len(expired))


def start_scheduler() -> None:
    scheduler.add_job(sync_all_accounts, IntervalTrigger(minutes=60), id="sync_accounts")
    scheduler.add_job(purge_expired_logs, IntervalTrigger(hours=24), id="purge_logs")
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler() -> None:
    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped")
