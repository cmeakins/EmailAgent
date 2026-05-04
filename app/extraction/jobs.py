import logging
import re
from dataclasses import dataclass, field
from typing import Optional
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


@dataclass
class ExtractedJob:
    title: str
    company: str
    location: Optional[str] = None
    salary: Optional[str] = None
    posting_url: Optional[str] = None
    source_board: Optional[str] = None


def extract_jobs_from_email(html_body: str, sender_email: str) -> list[ExtractedJob]:
    """Parse a job-board digest email and return individual job postings.

    Tries a per-sender deterministic parser first; falls back to the local LLM
    extractor for unknown senders.
    """
    domain = sender_email.split("@")[-1].lower() if "@" in sender_email else ""

    if "linkedin.com" in domain:
        return _parse_linkedin(html_body)
    if "indeed.com" in domain:
        return _parse_indeed(html_body)
    if "glassdoor.com" in domain:
        return _parse_glassdoor(html_body)

    return _parse_with_llm(html_body, domain)


def normalize(text: str) -> str:
    """Lowercase + strip for deduplication keys."""
    return re.sub(r"\s+", " ", text.lower().strip())


# ─── Per-sender parsers ───────────────────────────────────────────────────────

def _parse_linkedin(html: str) -> list[ExtractedJob]:
    """TODO: implement LinkedIn job alert HTML parser.

    LinkedIn job alert emails contain a list of job cards. Each card has:
    - Job title (anchor tag)
    - Company name
    - Location
    - Apply URL (tracking link → eventually lands on linkedin.com/jobs/view/...)
    """
    raise NotImplementedError("LinkedIn parser not yet implemented")


def _parse_indeed(html: str) -> list[ExtractedJob]:
    """TODO: implement Indeed job alert HTML parser."""
    raise NotImplementedError("Indeed parser not yet implemented")


def _parse_glassdoor(html: str) -> list[ExtractedJob]:
    """TODO: implement Glassdoor job alert HTML parser."""
    raise NotImplementedError("Glassdoor parser not yet implemented")


def _parse_with_llm(html: str, source_domain: str) -> list[ExtractedJob]:
    """Fall back to local LLM structured extraction for unknown job boards.

    TODO: strip HTML to plain text, send to Qwen3 with a structured extraction
    prompt, parse the JSON response into ExtractedJob objects.
    """
    raise NotImplementedError("LLM-based job extraction not yet implemented")
