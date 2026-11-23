"""The training modules and the track each role must complete.

The keys mirror QUIZ_ORDER in Frontend/src/i18n/landingQuiz.ts (the questions
live there, in three languages). `test_learning_api.py` reads that file and
fails when the two lists drift apart.

A track is what a role needs to do its job: a read-only person reads the panel
and the forecast; an analyst also loads data and runs purchasing; an
administrator also runs the team. Every module is open to every role — the
track only decides what counts toward the certificate.
"""
from __future__ import annotations

MODULES: tuple[str, ...] = ("start", "today", "inventory", "warehouses", "suppliers", "orders", "control",
                            "forecast", "assistant", "team", "concepts")

TRACKS: dict[str, tuple[str, ...]] = {
    "viewer": ("today", "forecast", "assistant", "concepts"),
    "analyst": ("start", "today", "inventory", "warehouses", "suppliers", "orders", "control",
                "forecast", "assistant", "concepts"),
    "admin": MODULES,
}

# Share of right answers that passes a module. The frontend shows the same
# threshold (LearnQuiz PASS_SHARE); the server decides.
PASS_SHARE = 0.8

# A module has a handful of questions; this only bounds what a request may send.
MAX_QUESTIONS = 50


def track_for(role: str) -> tuple[str, ...]:
    """The modules `role` must pass. An unknown role gets the read-only track."""
    return TRACKS.get(role, TRACKS["viewer"])


def needed_to_pass(total: int) -> int:
    """Right answers needed out of `total` (rounded up: 8 questions need 7)."""
    import math
    return math.ceil(total * PASS_SHARE - 1e-9)
