"""Retire a fact when the user corrects it under a *different* key.

Same-key supersession is handled by the backend at write time ("I live in
Porto" then "I live in Lisbon" both land on ``user_location``). This module
covers the case the extractor cannot: the correction arrives under a new key,
so nothing in the storage layer notices that it contradicts an older fact.

    user_preference   = "likes pizza"
    user_disliked_food = "no longer likes pizza"   -> user_preference retires

The rule is deliberately conservative, because wrongly retiring a fact loses
information the user never revoked. A fact is retired only when **both** hold:

1. the new value contains an explicit correction/negation cue ("no longer",
   "stopped", "actually", ...), and
2. at least ``RETIRE_OVERLAP`` of the old value's content words appear in the
   new value — i.e. the new statement is talking about the same thing.

"No longer likes sushi" therefore leaves "likes pizza" alone (overlap 0.5),
and "the pizza oven is broken" retires nothing (no cue). Retirement is a
supersession: the old row keeps its history and gains ``invalid_at``, so
nothing is silently deleted and the dashboard timeline still shows it.
"""

import logging
import re

from .stemmer import get_stemmer

log = logging.getLogger("cyrrus.corrections")

# Explicit cues that a statement changes or cancels something previously true.
# Bare words like "not" are excluded: "not sure about pizza" is not a
# correction, and the overlap rule alone should not be trusted without a cue.
CORRECTION_CUES = (
    "no longer",
    "not anymore",
    "not any more",
    "anymore",
    "no more",
    "stopped",
    "quit ",
    "gave up",
    "never",
    "don't",
    "dont",
    "do not",
    "doesn't",
    "does not",
    "instead",
    "rather than",
    "actually",
    "correction",
    "unsubscribed",
    "cancelled",
    "canceled",
)

# Share of the old value's content words that must reappear in the new value.
RETIRE_OVERLAP = 0.75

# Function words plus the cue words themselves: they carry no subject matter,
# so they must not create or dilute overlap between two statements.
_STOPWORDS = frozenset(
    """
    a an the and or but if of to in on at for with from by as
    i me my mine we us our you your he she it its they them their
    is are was were be been being am do does did done have has had
    that this these those there here then than so just very really
    about into over under again still also any some more most less
    no not never anymore longer instead rather actually
    don't dont doesn't doesnt didn't didnt do not
    """.split()
)

_WORD_RE = re.compile(r"[a-z0-9']+")

_QUESTION_START = re.compile(
    r"^\s*(?:what|why|how|when|where|who|whom|whose|which|do|does|did|"
    r"is|are|was|were|can|could|would|should|will|may|might)\b",
    re.IGNORECASE,
)


def _looks_like_question(text: str) -> bool:
    """Questions *about* a correction must not retire anything."""
    stripped = text.strip()
    return stripped.endswith("?") or bool(_QUESTION_START.match(stripped))


def is_correction(value: str) -> bool:
    """True when the value explicitly corrects or cancels something."""
    if not value:
        return False
    lowered = " %s " % value.lower()
    return any(cue in lowered for cue in CORRECTION_CUES)


def content_words(text: str) -> set:
    """Subject-matter words of a statement, with function and cue words removed."""
    if not text:
        return set()
    return {
        word
        for word in _WORD_RE.findall(text.lower())
        if word not in _STOPWORDS and len(word) > 1
    }


def _stemmed(text: str) -> set:
    """Stemmed content words, so 'likes' and 'like' count as the same word."""
    stemmer = get_stemmer()
    return {stemmer.stem(word) for word in content_words(text)}


def retired_keys(active_facts, keyword: str, value: str) -> list:
    """Keys of active facts that ``value`` corrects.

    ``active_facts`` is an iterable of ``(key, value)`` pairs for the same
    session. Only facts under a *different* key are considered: the same key is
    already superseded by the storage layer.
    """
    if not is_correction(value):
        return []

    new_words = _stemmed(value)
    if not new_words:
        return []

    retired = []
    for old_key, old_value in active_facts:
        if old_key == keyword:
            continue
        old_words = _stemmed(old_value)
        if not old_words:
            continue
        overlap = len(old_words & new_words) / len(old_words)
        if overlap >= RETIRE_OVERLAP:
            retired.append(old_key)
    return retired


def retired_keys_for_text(active_facts, text: str) -> list:
    """Keys of active facts that a raw user statement corrects.

    Same cue + overlap rule as :func:`retired_keys`, but the incoming side is
    a whole sentence ("I no longer like pizza") rather than an extracted fact
    value, and there is no incoming key to exclude — every active fact is a
    candidate.  Stems on both sides so "likes"/"like" match.
    """
    if _looks_like_question(text):
        return []
    if not is_correction(text):
        return []

    new_words = _stemmed(text)
    if not new_words:
        return []

    retired = []
    for old_key, old_value in active_facts:
        old_words = _stemmed(old_value)
        if not old_words:
            continue
        overlap = len(old_words & new_words) / len(old_words)
        if overlap >= RETIRE_OVERLAP:
            retired.append(old_key)
    return retired
