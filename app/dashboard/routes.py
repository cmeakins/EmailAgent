from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.db.database import get_session
from app.db.models import Email, Account, Job, SenderPolicy, DecisionLog, ReviewState, Category

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# ─── Main views ───────────────────────────────────────────────────────────────

@router.get("/", response_class=RedirectResponse)
def index():
    return RedirectResponse(url="/attention")


@router.get("/attention", response_class=HTMLResponse)
def needs_attention(request: Request, session: Session = Depends(get_session)):
    emails = session.exec(
        select(Email).where(Email.category.in_([Category.OPPORTUNITY, Category.BILL]))
        .order_by(Email.received_at.desc())
        .limit(50)
    ).all()
    return templates.TemplateResponse(
        "needs_attention.html", {"request": request, "emails": emails, "active": "attention"}
    )


@router.get("/review", response_class=HTMLResponse)
def needs_review(request: Request, session: Session = Depends(get_session)):
    emails = session.exec(
        select(Email).where(Email.review_state == ReviewState.NEEDS_REVIEW)
        .order_by(Email.received_at.desc())
        .limit(50)
    ).all()
    return templates.TemplateResponse(
        "needs_review.html", {"request": request, "emails": emails, "active": "review"}
    )


@router.get("/processed", response_class=HTMLResponse)
def processed(request: Request, session: Session = Depends(get_session)):
    logs = session.exec(
        select(DecisionLog).order_by(DecisionLog.created_at.desc()).limit(100)
    ).all()
    return templates.TemplateResponse(
        "processed.html", {"request": request, "logs": logs, "active": "processed"}
    )


@router.get("/newsletters", response_class=HTMLResponse)
def newsletters(request: Request, session: Session = Depends(get_session)):
    emails = session.exec(
        select(Email).where(Email.category == Category.LOW_PRIORITY)
        .order_by(Email.received_at.desc())
        .limit(100)
    ).all()
    return templates.TemplateResponse(
        "newsletters.html", {"request": request, "emails": emails, "active": "newsletters"}
    )


@router.get("/jobs", response_class=HTMLResponse)
def jobs(request: Request, session: Session = Depends(get_session)):
    job_list = session.exec(
        select(Job).order_by(Job.first_seen_at.desc()).limit(200)
    ).all()
    return templates.TemplateResponse(
        "jobs.html", {"request": request, "jobs": job_list, "active": "jobs"}
    )


@router.get("/rules", response_class=HTMLResponse)
def sender_rules(request: Request, session: Session = Depends(get_session)):
    policies = session.exec(select(SenderPolicy)).all()
    return templates.TemplateResponse(
        "sender_rules.html", {"request": request, "policies": policies, "active": "rules"}
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_view(request: Request, session: Session = Depends(get_session)):
    accounts = session.exec(select(Account)).all()
    return templates.TemplateResponse(
        "settings.html", {"request": request, "accounts": accounts, "active": "settings"}
    )


# ─── Actions ──────────────────────────────────────────────────────────────────

@router.post("/emails/{email_id}/action", response_class=HTMLResponse)
def email_action(
    email_id: str,
    action: str = Form(...),
    request: Request = None,
    session: Session = Depends(get_session),
):
    """Handle the 5 per-email action buttons from the dashboard."""
    from app.feedback.processor import record_feedback

    email = session.get(Email, email_id)
    if not email:
        return HTMLResponse("Not found", status_code=404)

    if action == "junk":
        email.category = Category.JUNK
    elif action == "important":
        email.category = Category.IMPORTANT
    elif action == "opportunity":
        email.category = Category.OPPORTUNITY
    elif action == "unsubscribe":
        # TODO: add to unsubscribe queue
        pass
    # "move" is handled via a separate form with category selection

    session.add(email)
    session.commit()

    # Return an empty 200 — HTMX will swap in the response
    return HTMLResponse("")


@router.post("/emails/{email_id}/feedback")
def email_feedback(
    email_id: str,
    decision_log_id: str = Form(...),
    user_decision: str = Form(...),
    correction_category: str | None = Form(default=None),
    session: Session = Depends(get_session),
):
    from app.feedback.processor import record_feedback
    record_feedback(email_id, decision_log_id, user_decision, correction_category, session)
    return HTMLResponse("")


@router.post("/decisions/{log_id}/undo", response_class=HTMLResponse)
def undo_action(log_id: str, session: Session = Depends(get_session)):
    log = session.get(DecisionLog, log_id)
    if not log:
        return HTMLResponse("Not found", status_code=404)
    account = session.get(Account, log.account_id)
    if not account:
        return HTMLResponse("Account not found", status_code=404)

    from app.actions.engine import ActionEngine
    engine = ActionEngine(account, session)
    success = engine.undo(log_id)
    return HTMLResponse("Undone" if success else "Undo failed")


@router.post("/sync", response_class=HTMLResponse)
def manual_sync():
    """Trigger an immediate sync of all accounts."""
    from app.scheduler import sync_all_accounts
    sync_all_accounts()
    return HTMLResponse("Sync triggered")


@router.post("/jobs/{job_id}/status", response_class=HTMLResponse)
def update_job_status(
    job_id: str,
    status: str = Form(...),
    session: Session = Depends(get_session),
):
    job = session.get(Job, job_id)
    if not job:
        return HTMLResponse("Not found", status_code=404)
    job.status = status
    session.add(job)
    session.commit()
    return HTMLResponse("")
