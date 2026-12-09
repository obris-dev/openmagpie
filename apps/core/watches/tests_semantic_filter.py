"""SemanticFilterAction.run: a score at or over the step's threshold passes, under
it gates, and the result records the threshold the run was judged against (so
an old run still reads true after the step's threshold changes). The engine is
stubbed (the extract tests' stub, judging a canned score); no live LLM, no
network (external fetch off in the config)."""

from __future__ import annotations

import ulid
from django.test import SimpleTestCase
from pydantic import BaseModel, ValidationError

from engine import registry as engine_registry
from openmagpie_schema.watch_actions import SemanticFilterConfig, SemanticFilterResult
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.actions.semantic_filter import SemanticFilterAction
from watches.models import WatchAction
from watches.tests_extract import _context, _item, _StubEngine


class SemanticFilterRunTests(SimpleTestCase):
    def setUp(self) -> None:
        # register() swaps the module-global engine; restore the real one after.
        self.addCleanup(setattr, engine_registry, "_engine", engine_registry._engine)

    def _run(self, score: float, threshold: float):
        engine_registry.register(_StubEngine(score=score))
        config = {"instructions": "coach hires", "threshold": threshold, "fetch_external_content": False}
        action = WatchAction(id=ulid.ulid(), kind="semantic_filter", config=config)
        return SemanticFilterAction().run(action, items=[_item()], context=_context())

    def test_records_the_threshold_it_was_judged_against(self) -> None:
        passed = self._run(0.91, 0.8)
        self.assertEqual(passed.state, WatchActionRunState.SUCCEEDED)
        self.assertEqual((passed.result["score"], passed.result["threshold"]), (0.91, 0.8))
        self.assertEqual(passed.result["model"], "m")  # the engine's answer

        gated = self._run(0.7, 0.75)
        self.assertEqual(gated.state, WatchActionRunState.GATED)
        self.assertEqual(gated.result["threshold"], 0.75)

    def test_a_run_records_any_bar_its_step_accepts(self) -> None:
        # The step's setting (FilterThreshold) narrows the record's base rule
        # (ScoreScale): every bar a step accepts, a run can record.
        for value in (1.0, 0.8, 0.01):
            with self.subTest(value=value):
                self.assertTrue(_accepts(SemanticFilterConfig, {"instructions": "x", "threshold": value}))
                self.assertTrue(_accepts(SemanticFilterResult, {"passed": True, "score": 0.5, "threshold": value}))

    def test_a_stored_bar_the_step_no_longer_allows_still_reads(self) -> None:
        # A record keeps the base rule, so a bar outside today's setting (0 here)
        # still reads back: tightening the setting never drops a run's result.
        self.assertFalse(_accepts(SemanticFilterConfig, {"instructions": "x", "threshold": 0.0}))
        self.assertTrue(_accepts(SemanticFilterResult, {"passed": True, "score": 0.5, "threshold": 0.0}))

    def test_nothing_off_the_score_scale_is_a_bar(self) -> None:
        for value in (1.01, -0.1):
            with self.subTest(value=value):
                self.assertFalse(_accepts(SemanticFilterConfig, {"instructions": "x", "threshold": value}))
                self.assertFalse(_accepts(SemanticFilterResult, {"passed": True, "score": 0.5, "threshold": value}))


def _accepts(model: type[BaseModel], data: dict[str, object]) -> bool:
    try:
        model.model_validate(data)
    except ValidationError:
        return False
    return True
