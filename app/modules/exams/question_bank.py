"""Reads the recruiter's question PDF. Pure functions: no database, no HTTP, no AI.

Expected format (a topic line applies to the questions below it):

    Topic: Python
    1. What does len([1, 2, 3]) return?
    A) 2
    B) 3
    C) 4
    D) 5
    Answer: B
"""

import io
import logging
import re
from dataclasses import dataclass, field
from pathlib import PurePath

from pypdf import PdfReader

from app.core.exceptions import InvalidInputError

logger = logging.getLogger(__name__)

MAX_BANK_BYTES = 2_000_000
MAX_BANK_PAGES = 40
MAX_BANK_CHARS = 120_000
MAX_QUESTIONS = 200
MAX_QUESTION_CHARS = 600
MAX_OPTION_CHARS = 300
MAX_TOPIC_CHARS = 80

TOPIC_RE = re.compile(r"^Topic\s*[:\-]\s*(.+)$", re.IGNORECASE)
ANSWER_RE = re.compile(r"^Answer\s*[:\-]\s*\(?([A-Ea-e])\)?\s*$", re.IGNORECASE)
QUESTION_RE = re.compile(r"^(?:Q(?:uestion)?\s*)?(\d{1,3})\s*[\).:]\s*(.+)$", re.IGNORECASE)
OPTION_RE = re.compile(r"^\(?([A-Ea-e])[\).:]\s*(.+)$")


@dataclass
class ParsedQuestion:
    position: int
    topic: str
    text: str
    options: list[str]
    correct_index: int


@dataclass
class _Draft:
    number: str
    topic: str
    text: str
    options: list[str] = field(default_factory=list)
    letters: list[str] = field(default_factory=list)
    answer: str | None = None


def validate_pdf_bytes(filename: str | None, data: bytes) -> str:
    name = PurePath((filename or "questions.pdf").replace("\\", "/")).name
    name = "".join(ch for ch in name if ch.isprintable())[:255] or "questions.pdf"
    if not name.lower().endswith(".pdf"):
        raise InvalidInputError("The question file must be a PDF.")
    if len(data) > MAX_BANK_BYTES:
        raise InvalidInputError("The question PDF is larger than 2 MB.")
    if not data.startswith(b"%PDF-"):
        raise InvalidInputError("The question file must be a real PDF.")
    return name


def extract_text(data: bytes) -> str:
    """CPU work: call it in a thread."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InvalidInputError("The PDF is password protected.")
        if len(reader.pages) > MAX_BANK_PAGES:
            raise InvalidInputError(f"The question PDF has more than {MAX_BANK_PAGES} pages.")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except InvalidInputError:
        raise
    except Exception:
        logger.warning("Could not read a question PDF", exc_info=True)
        raise InvalidInputError("The PDF could not be read.") from None
    text = text.replace("\x00", "").strip()
    if not text:
        raise InvalidInputError("No text found in the PDF. Scanned images are not supported.")
    return text[:MAX_BANK_CHARS]


def parse_questions(text: str) -> list[ParsedQuestion]:
    """Turn the PDF text into questions. Any broken question rejects the whole file with a clear list."""
    drafts: list[_Draft] = []
    topic = "General"
    current: _Draft | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if match := TOPIC_RE.match(line):
            topic = match.group(1).strip()[:MAX_TOPIC_CHARS] or "General"
            current = None
        elif current is not None and current.answer is None and (match := ANSWER_RE.match(line)):
            current.answer = match.group(1).upper()
        elif match := QUESTION_RE.match(line):
            current = _Draft(number=match.group(1), topic=topic, text=match.group(2).strip())
            drafts.append(current)
        elif current is not None and current.answer is None and (match := OPTION_RE.match(line)):
            current.letters.append(match.group(1).upper())
            current.options.append(match.group(2).strip())
        elif current is not None and current.answer is None:
            # A wrapped line: it belongs to the last option, or to the question text.
            if current.options:
                current.options[-1] += " " + line
            else:
                current.text += " " + line

    problems: list[str] = []
    parsed: list[ParsedQuestion] = []
    for draft in drafts:
        label = f"Question {draft.number} ({draft.topic})"
        expected = list("ABCDE"[: len(draft.letters)])
        if len(draft.options) < 2 or len(draft.options) > 5:
            problems.append(f"{label}: needs 2 to 5 options")
        elif draft.letters != expected:
            problems.append(f"{label}: options must be A, B, C ... in order")
        elif draft.answer is None:
            problems.append(f"{label}: no 'Answer:' line")
        elif draft.answer not in draft.letters:
            problems.append(f"{label}: the answer {draft.answer} is not one of the options")
        elif len(draft.text) > MAX_QUESTION_CHARS or any(len(o) > MAX_OPTION_CHARS for o in draft.options):
            problems.append(f"{label}: text is too long")
        else:
            parsed.append(
                ParsedQuestion(
                    position=len(parsed) + 1,
                    topic=draft.topic,
                    text=draft.text,
                    options=draft.options,
                    correct_index=draft.letters.index(draft.answer),
                )
            )

    if problems:
        shown = "; ".join(problems[:5]) + (f"; and {len(problems) - 5} more" if len(problems) > 5 else "")
        raise InvalidInputError(f"The question PDF has problems: {shown}.")
    if not parsed:
        raise InvalidInputError("No questions found. Use the format: '1. Question', 'A) option', 'Answer: B'.")
    if len(parsed) > MAX_QUESTIONS:
        raise InvalidInputError(f"The question PDF has more than {MAX_QUESTIONS} questions.")
    return parsed
