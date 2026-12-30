"""M3.1 harness, tested without a model: grading rules and wiring.

The harness itself is model-gated (it prints NOT RUN when no endpoint answers),
so these tests use a scripted reader and never touch the network.
"""
import asyncio
import pathlib
import sys

import pytest

BENCH_DIR = pathlib.Path(__file__).resolve().parents[1] / "devtools" / "bench"
sys.path.insert(0, str(BENCH_DIR))

import answers  # noqa: E402
import bench  # noqa: E402


class EchoReader:
    """A perfect reader: echoes the value it was told to need, from the notes.

    Stands in for a model that answers correctly whenever the context supports
    it, which is exactly what the harness must detect.
    """

    def __init__(self, values):
        self.values = values
        self.model = "echo"

    def available(self):
        return True

    def complete(self, messages):
        notes = messages[-1]["content"]
        for value in self.values:
            if answers.normalize(value) in answers.normalize(notes):
                return value, 10
        return "I don't know.", 10


def test_correct_answer_needs_every_value_and_ignores_case_and_punctuation():
    category = answers.score_answer(
        "Your name is Alice!", {"user_name": "Alice"}, []
    )
    assert category == "correct"


def test_multi_value_question_requires_all_values():
    need = {"user_name": "Alice", "user_city": "Paris"}
    assert answers.score_answer("Alice, Paris.", need, []) == "correct"
    assert answers.score_answer("Alice.", need, []) == "wrong"


def test_forbidden_value_makes_a_correct_looking_answer_stale():
    category = answers.score_answer(
        "You live in Berlin.", {"user_city": "Paris"}, [("user_city", "Berlin")]
    )
    assert category == "stale"


def test_stale_wins_over_correct_when_both_appear():
    """An answer containing the right AND the retired value is a memory failure."""
    category = answers.score_answer(
        "likes pizza; no longer likes pizza",
        {"user_disliked_food": "no longer likes pizza"},
        [("user_preference", "likes pizza")],
    )
    assert category == "stale"


@pytest.mark.parametrize(
    "answer",
    ["I don't know.", "I don't know", "i dont know", "", "  "],
)
def test_refusals_are_scored_apart_from_wrong_answers(answer):
    assert answers.score_answer(answer, {"user_name": "Alice"}, []) == "refused"


def test_notes_and_question_reach_the_model():
    messages = answers.build_messages("what is my name?", [("user_name", "Alice")])
    assert messages[0]["role"] == "system"
    assert "user name: Alice" in messages[1]["content"]
    assert messages[1]["content"].rstrip().endswith("QUESTION: what is my name?")


@pytest.mark.asyncio
async def test_context_that_supports_the_answer_scores_correct_end_to_end():
    """cyrrus injects the fact -> correct; no_memory injects nothing -> refused."""
    scenario = {
        "name": "smoke",
        "steps": [
            bench.store_step("s", "user_name", "Alice"),
            bench.probe_step("s", "what is my name?", need={"user_name": "Alice"},
                             forbidden=[]),
        ],
    }
    model = EchoReader(["Alice"])
    rows = await answers.evaluate(
        [scenario], model, per_scenario=1,
        strategy_names=["no_memory", "cyrrus"],
    )
    table = answers.summarise(rows, ["no_memory", "cyrrus"])

    assert table["cyrrus"]["accuracy"] == 1.0
    assert table["cyrrus"]["refusals"] == 0
    assert table["no_memory"]["accuracy"] == 0.0
    assert table["no_memory"]["refusals"] == 1


def test_harness_reports_not_run_without_a_model(capsys, monkeypatch):
    """Offline must be loud, never a fabricated score."""
    class Offline:
        model = "none"

        def available(self):
            return False

    monkeypatch.setattr(answers, "OpenAICompatibleModel", lambda *a, **k: Offline())
    args = type("Args", (), {
        "base_url": "http://127.0.0.1:1/v1", "model": "none", "timeout": 1,
        "per_scenario": 1, "scenarios": "updated_fact", "strategies": "cyrrus",
        "json": "", "scripted": "", "verbose": False,
    })()

    code = asyncio.run(answers.main_async(args))

    assert code == 2
    assert "NOT RUN" in capsys.readouterr().out
