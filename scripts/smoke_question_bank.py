"""Checks the question PDF reader without a database or an AI.

Run from the project root:  uv run python -m scripts.smoke_question_bank
"""

import sys

from app.core.exceptions import InvalidInputError
from app.modules.exams.question_bank import extract_text, parse_questions, validate_pdf_bytes
from scripts.sample_pdf import make_pdf

GOOD = [
    "Topic: Python",
    "1. What does len([1, 2, 3]) return?",
    "A) 2", "B) 3", "C) 4", "D) 5",
    "Answer: B",
    "2. Which keyword defines a function and the line",
    "wraps onto the next line?",
    "A) def", "B) fun", "C) lambda only",
    "Answer: A",
    "Topic: SQL",
    "3. Which clause filters rows?",
    "A) ORDER BY", "B) WHERE",
    "Answer: B",
]

ok = fail = 0


def check(name: str, cond: bool) -> None:
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok += bool(cond)
    fail += not cond


def rejects(name: str, lines: list[str], needle: str) -> None:
    try:
        parse_questions("\n".join(lines))
    except InvalidInputError as exc:
        check(name, needle in exc.message)
    else:
        check(name, False)


def main() -> int:
    pdf = make_pdf(GOOD)
    check("validate_pdf_bytes accepts a pdf", validate_pdf_bytes("q.pdf", pdf) == "q.pdf")
    qs = parse_questions(extract_text(pdf))
    check("3 questions parsed from the real PDF", len(qs) == 3)
    check("topics follow the Topic: lines", [q.topic for q in qs] == ["Python", "Python", "SQL"])
    check("correct_index is right", [q.correct_index for q in qs] == [1, 0, 1])
    check("wrapped question line is joined", "wraps onto the next line?" in qs[1].text)
    check("positions are 1..n", [q.position for q in qs] == [1, 2, 3])

    rejects("missing Answer line", ["1. Q?", "A) x", "B) y"], "no 'Answer:' line")
    rejects("answer not among options", ["1. Q?", "A) x", "B) y", "Answer: D"], "not one of the options")
    rejects("one option only", ["1. Q?", "A) x", "Answer: A"], "2 to 5 options")
    rejects("options out of order", ["1. Q?", "B) x", "A) y", "Answer: A"], "in order")
    rejects("no questions at all", ["hello world"], "No questions found")

    bad_files = {
        "non-pdf name": ("q.txt", pdf),
        "fake pdf bytes": ("q.pdf", b"not a pdf"),
        "file over 2 MB": ("q.pdf", b"%PDF-" + b"0" * 2_000_001),
    }
    for name, args in bad_files.items():
        try:
            validate_pdf_bytes(*args)
        except InvalidInputError:
            check(name + " rejected", True)
        else:
            check(name + " rejected", False)
    try:
        extract_text(make_pdf([]))
    except InvalidInputError as exc:
        check("PDF without text rejected", "No text" in exc.message)
    else:
        check("PDF without text rejected", False)

    print(f"{ok} PASS, {fail} FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
