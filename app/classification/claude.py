import json
import logging
from dataclasses import dataclass

import anthropic

from app.config import settings
from app.db.models import Email
from app.classification.local_llm import ClassificationResult

logger = logging.getLogger(__name__)

# Senders that must never be routed to the Claude API (privacy exclusions).
CLAUDE_EXCLUDED_DOMAINS: set[str] = {
    # Banks / financial — add your specific institutions here
    "chase.com", "bankofamerica.com", "wellsfargo.com", "citi.com",
    "discover.com", "capitalone.com", "usbank.com", "schwab.com",
    "fidelity.com", "vanguard.com",
    # Healthcare
    "mychart.com", "athenahealth.com", "epic.com",
    # Add more as needed
}

SYSTEM_PROMPT = (
    "You are a second-opinion email classifier. A local model already classified "
    "this email. Review the details and either confirm or override the classification. "
    "Respond with a JSON object only — no prose, no markdown."
)

USER_PROMPT = """Email details:
From: {sender_name} <{sender_email}>
Subject: {subject}
Snippet: {snippet}
Has attachment: {has_attachment}

Local model said: category={local_category}, confidence={local_confidence:.2f}

Respond with exactly this JSON structure:
{{
  "category": "OPPORTUNITY|IMPORTANT|LOW_PRIORITY|JUNK",
  "confidence": 0.0-1.0,
  "reasoning": "one sentence",
  "suggested_action": "NO_ACTION|LABEL|ARCHIVE|MARK_READ|TRASH|ESCALATE_TO_USER"
}}"""


def _is_excluded(email: Email) -> bool:
    domain = email.sender_email.split("@")[-1].lower() if "@" in email.sender_email else ""
    return domain in CLAUDE_EXCLUDED_DOMAINS


def classify_with_claude(
    email: Email,
    local_result: ClassificationResult | None = None,
) -> ClassificationResult:
    """Call Claude for a second opinion. Returns a ClassificationResult.

    Will NOT be called for senders in CLAUDE_EXCLUDED_DOMAINS — callers should
    check _is_excluded() first, but this function enforces the rule defensively.
    """
    if _is_excluded(email):
        logger.debug("Skipping Claude for excluded domain: %s", email.sender_email)
        return local_result or ClassificationResult(
            category="LOW_PRIORITY",
            confidence=0.5,
            reasoning="Excluded from Claude routing",
            suggested_action="NO_ACTION",
            source="excluded",
        )

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    user_content = USER_PROMPT.format(
        sender_name=email.sender_name,
        sender_email=email.sender_email,
        subject=email.subject,
        snippet=email.body_snippet[:500],
        has_attachment=email.has_attachment,
        local_category=local_result.category if local_result else "unknown",
        local_confidence=local_result.confidence if local_result else 0.0,
    )

    try:
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=256,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        raw = message.content[0].text.strip()
        data = json.loads(raw)
        return ClassificationResult(
            category=data["category"],
            confidence=float(data["confidence"]),
            reasoning=data["reasoning"],
            suggested_action=data["suggested_action"],
            source="claude",
        )
    except Exception:
        logger.exception("Claude classification failed for email %s", email.id)
        return local_result or ClassificationResult(
            category="LOW_PRIORITY",
            confidence=0.0,
            reasoning="Claude classification failed",
            suggested_action="NO_ACTION",
            source="claude_error",
        )
