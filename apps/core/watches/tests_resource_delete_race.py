"""A resource's delete (a saved webhook, a saved OpenBower signal) and a
step pointed at it at the same moment, in two real transactions: one of
them is refused, never both through (a step left pointing at a resource
that's gone). The same two races for each kind."""

import threading
import time
from typing import Any, ClassVar
from unittest import mock

import ulid
from django.db import connection, models
from django.test import TransactionTestCase

from integrations.models import OpenBowerSignal
from integrations.testing import stored_signal
from openmagpie_schema.watch import build_watch_action_input
from openmagpie_schema.watch_actions import ActionResource
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.models import WatchAction
from watches.operations.resource_steps import ResourceDeleteOperation, ResourceInUseError
from watches.policy import PolicyError
from watches.services import WatchActionService, WatchService
from webhooks.models import Webhook
from webhooks.testing import stored_webhook

URL = "https://hooks.example.com/in"
SIGNAL_URL = "https://bower.example.com/v1/signals/01SIG/ingest/tok"


class _DeleteRaces(TransactionTestCase):
    """The two races; a subclass says which kind of resource, its step, and
    its saved row. Not collected itself: deleted from the module below."""

    kind: ClassVar[ActionResourceKind]
    step_kind: ClassVar[str]
    model: ClassVar[type[models.Model]]

    def own_config(self) -> dict[str, Any]:
        raise NotImplementedError

    def pointer_config(self, resource_id: str) -> dict[str, Any]:
        raise NotImplementedError

    def saved(self, account_id: str) -> models.Model:
        raise NotImplementedError

    def setUp(self) -> None:
        self.account_id = str(ulid.ulid())
        self.resource_id = str(self.saved(self.account_id).pk)
        own = build_watch_action_input(kind=self.step_kind, config=self.own_config())
        watch = WatchService(account_id=self.account_id).create(
            user_id="u", name="w", feed_ids=[], actions=[own], is_active=False
        )
        self.step = WatchAction.objects.get(path_id=watch.initial_path_id)
        self.results: dict[str, Any] = {}

    def _point(self) -> None:
        spec = build_watch_action_input(kind=self.step_kind, config=self.pointer_config(self.resource_id))
        try:
            WatchService(account_id=self.account_id).action_svc.set_config(
                WatchAction.objects.get(id=self.step.id), spec=spec
            )
            self.results["save"] = "saved"
        except PolicyError:
            self.results["save"] = "refused"
        finally:
            connection.close()

    def _delete(self) -> None:
        try:
            ResourceDeleteOperation(self.account_id, ActionResource(self.kind, self.resource_id)).run()
            self.results["delete"] = "deleted"
        except ResourceInUseError:
            self.results["delete"] = "in use"
        finally:
            connection.close()

    def test_a_delete_between_a_saves_check_and_its_write_refuses_the_save(self) -> None:
        checked, go_on = threading.Event(), threading.Event()
        real = WatchActionService.resource_of

        def check_then_wait(*args: Any) -> Any:
            found = real(*args)
            checked.set()
            go_on.wait(5)
            return found

        with mock.patch.object(WatchActionService, "resource_of", autospec=True, side_effect=check_then_wait):
            save = threading.Thread(target=self._point)
            save.start()
            self.assertTrue(checked.wait(5))
            self._delete()  # the whole delete, while the save waits to write
            go_on.set()
            save.join(10)
        self.assertEqual(self.results, {"delete": "deleted", "save": "refused"})
        self.assertIsNone(WatchAction.objects.get(id=self.step.id).resource)

    def test_a_delete_waits_for_a_save_holding_the_lock_then_sees_the_step(self) -> None:
        locked, go_on = threading.Event(), threading.Event()
        real = WatchActionService.lock_resources

        def lock_then_wait(*args: Any) -> None:
            real(*args)
            locked.set()
            go_on.wait(5)

        with mock.patch.object(WatchActionService, "lock_resources", autospec=True, side_effect=lock_then_wait):
            save = threading.Thread(target=self._point)
            save.start()
            self.assertTrue(locked.wait(5))
            delete = threading.Thread(target=self._delete)
            delete.start()
            time.sleep(0.5)
            self.assertTrue(delete.is_alive(), "the delete should wait on the save's lock")
            go_on.set()
            save.join(10)
            delete.join(10)
        self.assertEqual(self.results, {"save": "saved", "delete": "in use"})
        self.assertTrue(self.model.objects.filter(pk=self.resource_id).exists())


class WebhookDeleteRaceTests(_DeleteRaces):
    kind = ActionResourceKind.WEBHOOK
    step_kind = "webhook"
    model = Webhook

    def own_config(self) -> dict[str, Any]:
        return {"url": URL, "delivery": "instant", "fields": {}}

    def pointer_config(self, resource_id: str) -> dict[str, Any]:
        return {"webhook_id": resource_id, "delivery": "instant", "fields": {}}

    def saved(self, account_id: str) -> models.Model:
        return stored_webhook(account_id=account_id, name="Hiring alerts", target={"url": URL})


class SignalDeleteRaceTests(_DeleteRaces):
    kind = ActionResourceKind.OPENBOWER_SIGNAL
    step_kind = "bower"
    model = OpenBowerSignal

    def own_config(self) -> dict[str, Any]:
        return {"url": SIGNAL_URL, "columns": {"c_title": "title"}, "delivery": "instant"}

    def pointer_config(self, resource_id: str) -> dict[str, Any]:
        return {"signal_id": resource_id, "columns": {"c_title": "title"}, "delivery": "instant"}

    def saved(self, account_id: str) -> models.Model:
        return stored_signal(account_id=account_id, name="Hiring leads", url=SIGNAL_URL)


# The base has no kind of its own: only its subclasses run the races.
del _DeleteRaces
