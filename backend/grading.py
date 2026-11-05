"""Letter grades, computed on read from Submission.score -- never stored.

Two score scales feed the same letters:
  quiz        score is a percent, 0-100
  assignment  score is the facilitator's rubric, 0-4 (halves etc. allowed)

Both scales are anchored to the platform's pass lines so a letter never
contradicts pass/fail: a quiz pass is 70% and the certificate's assignment
minimum is 2/4, and both land exactly on C-. Everything below C- but at or
above the D line is a D; below that is an F.
"""

# (minimum score, letter), highest first. A score gets the first band it meets.
_QUIZ_BANDS = [
    (97, "A+"), (93, "A"), (90, "A-"),
    (87, "B+"), (83, "B"), (80, "B-"),
    (77, "C+"), (73, "C"), (70, "C-"),
    (60, "D"),
]
_ASSIGNMENT_BANDS = [
    (3.9, "A+"), (3.7, "A"), (3.5, "A-"),
    (3.2, "B+"), (3.0, "B"), (2.7, "B-"),
    (2.4, "C+"), (2.2, "C"), (2.0, "C-"),
    (1.0, "D"),
]
_RANGES = {"quiz": (0, 100, _QUIZ_BANDS), "assignment": (0, 4, _ASSIGNMENT_BANDS)}


def letter_grade(score: float | None, kind: str) -> str | None:
    """Return the letter for a score, or None if it isn't graded yet
    (score is None, e.g. an assignment still waiting on a facilitator).

    kind is "quiz" (percent 0-100) or "assignment" (rubric 0-4). Raises
    ValueError for an unknown kind or a score outside that kind's range.
    """
    if kind not in _RANGES:
        raise ValueError(f"kind must be 'quiz' or 'assignment', not {kind!r}")
    if score is None:
        return None
    low, high, bands = _RANGES[kind]
    if not low <= score <= high:
        raise ValueError(f"{kind} score must be between {low} and {high}, got {score}")
    # Scores are stored rounded (quiz: 1 decimal); rounding here keeps float
    # noise like 89.99999999 from falling a band short.
    score = round(score, 2)
    for minimum, letter in bands:
        if score >= minimum:
            return letter
    return "F"
