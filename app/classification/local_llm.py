import json
import logging
from dataclasses import dataclass
from typing import Optional

from app.config import settings
from app.db.models import Email

logger = logging.getLogger(__name__)

CLASSIFICATION_PROMPT = """You are an email classifier. Given the email details below, respond with a JSON object only.

Email:
From: {sender_name} <{sender_email}>
Subject: {subject}
Snippet: {snippet}
Has attachment: {has_attachment}

Respond with exactly this JSON structure:
{{
  "category": "OPPORTUNITY|IMPORTANT|LOW_PRIORITY|JUNK",
  "confidence": 0.0-1.0,
  "reasoning": "one sentence",
  "suggested_action": "NO_ACTION|LABEL|ARCHIVE|MARK_READ|TRASH|ESCALATE_TO_USER"
}}"""


@dataclass
class ClassificationResult:
    category: str
    confidence: float
    reasoning: str
    suggested_action: str
    source: str = "local_llm"


def classify_with_local_llm(email: Email) -> ClassificationResult:
    """Send the email to Qwen3 via Ollama and return a classification result."""
    import ollama

    prompt = CLASSIFICATION_PROMPT.format(
        sender_name=email.sender_name,
        sender_email=email.sender_email,
        subject=email.subject,
        snippet=email.body_snippet[:500],
        has_attachment=email.has_attachment,
    )

    try:
        response = ollama.chat(
            model=settings.ollama_model,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0},
        )
        raw = response["message"]["content"].strip()
        data = json.loads(raw)
        return ClassificationResult(
            category=data["category"],
            confidence=float(data["confidence"]),
            reasoning=data["reasoning"],
            suggested_action=data["suggested_action"],
        )
    except Exception:
        logger.exception("Local LLM classification failed for email %s", email.id)
        return ClassificationResult(
            category="LOW_PRIORITY",
            confidence=0.0,
            reasoning="Classification failed — defaulting to LOW_PRIORITY",
            suggested_action="NO_ACTION",
        )
