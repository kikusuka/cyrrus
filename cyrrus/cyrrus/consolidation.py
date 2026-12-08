"""Optional LLM consolidation (M3.4).

Heuristics remain the default memory pipeline: same-key supersession,
spoken-correction retirement, topic expiry.  When explicitly enabled,
``LLMConsolidator`` asks the user's own model to review newly extracted
facts against the most related existing facts and propose one decision per
new fact:

- ``add``    — store the new fact (the default outcome);
- ``update`` — the new fact corrects an existing fact: store the new value
  under the *existing* key so supersession replaces it, and do not store it
  under the new key;
- ``delete`` — the new fact contradicts an existing fact: retire (not
  delete) the existing fact's current row; the new fact is still stored;
- ``noop``   — the new fact adds nothing: do not store it.

Every decision is logged.  Unknown/malformed model output falls back to
``add``, i.e. exactly the behaviour without consolidation — the feature
fails open to the heuristic path, never to data loss.

Privacy: enabling consolidation sends fact keys and values to the
configured model endpoint for a decision.  It is the same endpoint chat
already uses, but it is a second, automatic use of your memories — enable
it only if you accept that, and know that it is OFF by default.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Dict, Iterable, List, Optional

log = logging.getLogger("cyrrus.consolidation")

DECISIONS = ("add", "update", "delete", "noop")

MAX_CANDIDATES = 5
DEFAULT_TIMEOUT = 30.0


def _fact_line(fact: Dict[str, Any]) -> str:
    return "%s = %s" % (fact.get("key", "?"), fact.get("value", ""))


def build_consolidation_prompt(
    new_facts: Dict[str, str], candidates: List[Dict[str, Any]]
) -> List[Dict[str, str]]:
    """Messages for the consolidation decision call."""
    system = (
        "You maintain a user's long-term memory. You are given NEW facts just "
        "learned this turn and CANDIDATE facts already stored. For each NEW "
        "fact output exactly one JSON object on one line: "
        '{"new_key": "...", "action": "add|update|delete|noop", '
        '"target_key": "..." or null, "reason": "short"}. '
        "Use update when the new fact corrects or extends an existing fact "
        "(target_key = that fact's key). Use delete when the new fact means "
        "an existing fact is no longer true (target_key = that fact's key). "
        "Use noop when the new fact is already covered or adds nothing. "
        "Use add otherwise. Output ONLY the JSON lines, no prose."
    )
    new_lines = "\n".join(
        "%s = %s" % (key, value) for key, value in new_facts.items()
    )
    cand_lines = "\n".join(_fact_line(c) for c in candidates) or "(none)"
    user = (
        "NEW FACTS:\n%s\n\nCANDIDATE EXISTING FACTS:\n%s"
        % (new_lines, cand_lines)
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


_JSON_LINE = re.compile(r"\{.*\}")


def parse_decisions(text: str) -> List[Dict[str, Any]]:
    """Parse model output into decision dicts; tolerant of fences/prose.

    Returns only well-formed objects with a string ``new_key`` and an
    action in DECISIONS.  Anything else is dropped (caller defaults to add).
    """
    decisions: List[Dict[str, Any]] = []
    if not text:
        return decisions
    # Prefer a fenced block, then any line that is a JSON object.
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    chunks = fenced if fenced else text.splitlines()
    for chunk in chunks:
        for match in _JSON_LINE.finditer(chunk):
            try:
                obj = json.loads(match.group(0))
            except (ValueError, TypeError):
                continue
            if not isinstance(obj, dict):
                continue
            new_key = obj.get("new_key")
            action = obj.get("action")
            if not isinstance(new_key, str) or not new_key.strip():
                continue
            if action not in DECISIONS:
                continue
            target = obj.get("target_key")
            decisions.append(
                {
                    "new_key": new_key.strip(),
                    "action": action,
                    "target_key": target.strip()
                    if isinstance(target, str) and target.strip()
                    else None,
                    "reason": str(obj.get("reason") or "")[:200],
                }
            )
    return decisions


class LLMConsolidator:
    """Asks an injected async llm_call(messages) -> str for decisions.

    ``llm_call`` is the same callable Projector already uses for chat, so
    consolidation uses whatever model the user configured — there is no
    separate memory-model setting in v1.
    """

    def __init__(
        self,
        llm_call,
        timeout: float = DEFAULT_TIMEOUT,
        max_candidates: int = MAX_CANDIDATES,
    ):
        if not asyncio.iscoroutinefunction(llm_call):
            raise TypeError("llm_call must be an async function")
        self.llm_call = llm_call
        self.timeout = float(timeout)
        self.max_candidates = int(max_candidates)

    async def decide(
        self,
        new_facts: Dict[str, str],
        candidates: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Return parsed decisions; [] on any failure (fail-open to 'add')."""
        if not new_facts:
            return []
        messages = build_consolidation_prompt(
            new_facts, candidates[: self.max_candidates]
        )
        try:
            text = await asyncio.wait_for(
                self.llm_call(messages), timeout=self.timeout
            )
        except Exception as exc:
            log.warning("Consolidation call failed (%s); keeping heuristics.", exc)
            return []
        decisions = parse_decisions(
            text if isinstance(text, str) else str(text)
        )
        log.info(
            "Consolidation: %d new fact(s), %d candidate(s), %d decision(s).",
            len(new_facts),
            len(candidates),
            len(decisions),
        )
        for d in decisions:
            log.info(
                "  %s -> %s%s (%s)",
                d["new_key"],
                d["action"],
                " target=%s" % d["target_key"] if d["target_key"] else "",
                d["reason"],
            )
        return decisions
