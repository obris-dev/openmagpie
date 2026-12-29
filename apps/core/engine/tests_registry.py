"""The engine registry: one engine class per connection kind, an engine
built once per connection's settings (and again when they change), and the
test stub that stands in for every connection's."""

from unittest import mock

from django.test import SimpleTestCase, override_settings

from engine import registry
from engine.engines import OpenAICompatEngine
from engine.tests import _client, _engine, _patch_client
from openmagpie_schema.connections import LLMApi, OpenAICompatSettings, ReasoningEffort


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

    def test_a_change_of_alias_builds_a_new_engine(self) -> None:
        llm = OpenAICompatSettings(base_url="http://localhost:11434/v1", default_model="m")
        with override_settings(LLM_LOCALHOST_ALIAS=""):
            typed = registry.engine_of(llm)
        with override_settings(LLM_LOCALHOST_ALIAS="host.docker.internal"):
            aliased = registry.engine_of(llm)
        # FAILS (an engine reaching the wrong machine) if the alias isn't part of what an engine is kept by.
        assert isinstance(typed, OpenAICompatEngine) and isinstance(aliased, OpenAICompatEngine)
        self.assertEqual(
            (typed.reached_url, aliased.reached_url, aliased.base_url),
            ("http://localhost:11434/v1", "http://host.docker.internal:11434/v1", "http://localhost:11434/v1"),
        )

    def test_new_settings_build_a_new_engine(self) -> None:
        llm = OpenAICompatSettings(base_url="http://llm.test/v1", default_model="m")
        self.assertIsNot(registry.engine_of(llm), registry.engine_of(llm.model_copy(update={"default_model": "n"})))

    def test_an_engine_built_before_a_patched_client_isnt_used_within_it_or_after(self) -> None:
        llm = OpenAICompatSettings(base_url="http://llm.test/v1", default_model="m")
        before = registry.engine_of(llm)
        client = _client()
        with _patch_client(client):
            within = registry.engine_of(llm)
        # FAILS (the engine built with the real client reused) if the cache outlives the patch.
        self.assertIsNot(within, before)
        self.assertIs(getattr(within, "_openai", None), client)
        self.assertIsNot(registry.engine_of(llm), within)

    @override_settings(ENGINE_MAX_RETRIES=9)
    def test_a_change_of_retries_builds_a_new_engine(self) -> None:
        llm = OpenAICompatSettings(base_url="http://llm.test/v1", default_model="m")
        engine = registry.engine_of(llm)
        with override_settings(ENGINE_MAX_RETRIES=2):
            self.assertIsNot(registry.engine_of(llm), engine)

    def test_register_overrides_every_connection(self) -> None:
        fake = _engine()
        registry.register(fake)
        self.assertIs(registry.engine_for("any-account", None), fake)


class EngineTableTests(SimpleTestCase):
    def test_engine_of_builds_through_the_apis_entry(self) -> None:
        stub = mock.Mock(name="engine")
        llm = OpenAICompatSettings(base_url="http://table.test/v1", default_model="m1")
        with mock.patch.dict(registry.ENGINES, {LLMApi.OPENAI_COMPAT: lambda *_: stub}):
            registry.forget_built()
            self.assertIs(registry.engine_of(llm), stub)
        registry.forget_built()

    def test_settings_of_an_api_with_no_engine_raise(self) -> None:
        llm = OpenAICompatSettings(base_url="http://table.test/v1", default_model="m1")
        with mock.patch.dict(registry.ENGINES, clear=True), self.assertRaises(ValueError):
            registry.engine_of(llm)
