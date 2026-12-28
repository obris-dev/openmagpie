"""The engine registry: one engine class per connection kind, an engine
built once per connection's settings (and again when they change), and the
test stub that stands in for every connection's."""

from django.test import SimpleTestCase

from engine import registry
from engine.engines import OpenAICompatEngine
from engine.tests import _engine
from openmagpie_schema.connections import OpenAICompatSettings, ReasoningEffort


class RegistryTests(SimpleTestCase):
    def setUp(self) -> None:
        self.addCleanup(registry.register, None)

    def test_only_the_openai_compat_kind_is_recognized(self) -> None:
        self.assertEqual(registry.kinds(), ["openai_compat"])

    def test_a_connection_builds_its_engine_once(self) -> None:
        llm = OpenAICompatSettings(
            base_url="http://llm.test/v1", default_model="m", reasoning_effort=ReasoningEffort.NONE
        )
        engine = registry.engine_of(llm)
        assert isinstance(engine, OpenAICompatEngine)
        self.assertEqual(
            (engine.base_url, engine.default_model, engine.reasoning_effort), ("http://llm.test/v1", "m", "none")
        )
        self.assertIs(registry.engine_of(llm.model_copy()), engine)

    def test_new_settings_build_a_new_engine(self) -> None:
        llm = OpenAICompatSettings(base_url="http://llm.test/v1", default_model="m")
        self.assertIsNot(registry.engine_of(llm), registry.engine_of(llm.model_copy(update={"default_model": "n"})))

    def test_register_overrides_every_connection(self) -> None:
        fake = _engine()
        registry.register(fake)
        self.assertIs(registry.engine_for("any-account", None), fake)
