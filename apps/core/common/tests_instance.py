"""`/v1/instance` and the OPENMAGPIE_DEPLOYMENT parse behind it."""

import os
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from auth_api.cookies import AUTH_COOKIE_NAME
from common.env import env_enum
from openmagpie_schema.instance import DeploymentMode, InstanceInfo

_URL = "/v1/instance"


class InstanceViewTests(TestCase):
    def test_defaults_to_self_hosted(self) -> None:
        response = APIClient().get(_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(InstanceInfo.model_validate(response.json()).deployment, DeploymentMode.SELF_HOSTED)

    @override_settings(OPENMAGPIE_DEPLOYMENT=DeploymentMode.HOSTED)
    def test_reports_hosted(self) -> None:
        self.assertEqual(APIClient().get(_URL).json()["deployment"], "hosted")

    def test_a_dead_session_cookie_is_not_a_401(self) -> None:
        client = APIClient()
        client.cookies[AUTH_COOKIE_NAME] = "revoked-or-expired"
        client.credentials(HTTP_AUTHORIZATION="Bearer revoked-or-expired")

        self.assertEqual(client.get(_URL).status_code, 200)


class EnvEnumTests(SimpleTestCase):
    def test_unset_is_the_default(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIs(env_enum("MODE", DeploymentMode, DeploymentMode.SELF_HOSTED), DeploymentMode.SELF_HOSTED)

    def test_tolerates_case_and_whitespace(self) -> None:
        with mock.patch.dict(os.environ, {"MODE": " Hosted\n"}):
            self.assertIs(env_enum("MODE", DeploymentMode, DeploymentMode.SELF_HOSTED), DeploymentMode.HOSTED)

    def test_an_unknown_value_refuses_to_boot(self) -> None:
        with mock.patch.dict(os.environ, {"MODE": "hostd"}), self.assertRaisesMessage(ImproperlyConfigured, "hostd"):
            env_enum("MODE", DeploymentMode, DeploymentMode.SELF_HOSTED)
