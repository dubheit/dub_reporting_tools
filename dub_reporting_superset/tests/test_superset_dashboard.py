from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

REQUESTS = "odoo.addons.dub_reporting_superset.models.res_company.requests.Session.request"


@tagged("post_install", "-at_install")
class TestSupersetDashboard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({
            "superset_url": "http://superset.test:8088/",
            "superset_username": "service",
            "superset_password": "secret",
        })
        cls.group = cls.env.ref("base.group_partner_manager")
        cls.reader = cls.env["res.users"].create({
            "name": "O'Reader",
            "login": "superset_reader",
            "groups_id": [Command.set([cls.env.ref("base.group_user").id, cls.group.id])],
        })
        cls.outsider = cls.env["res.users"].create({
            "name": "Outsider",
            "login": "superset_outsider",
            "groups_id": [Command.set([cls.env.ref("base.group_user").id])],
        })
        cls.dashboard = cls.env["dub.superset.dashboard"].create({
            "name": "Sales",
            "embed_uuid": "11111111-2222-3333-4444-555555555555",
            "group_ids": [Command.set(cls.group.ids)],
            "rule_ids": [
                Command.create({"clause": "salesman_id = {user_id}"}),
                Command.create({
                    "dataset": 7,
                    "clause": "company_id IN ({company_ids}) AND login = {user_login}",
                }),
            ],
        })

    def _superset(self, token="guest-token"):
        """Fake Superset: the calls are the login, the CSRF token and the
        guest token request."""
        login = MagicMock()
        login.json.return_value = {"access_token": "service-token"}
        csrf = MagicMock()
        csrf.json.return_value = {"result": "csrf-token"}
        guest = MagicMock()
        guest.json.return_value = {"token": token}
        return patch(REQUESTS, side_effect=[login, csrf, guest])

    def test_guest_token_is_limited_to_dashboard_and_user(self):
        dashboard = self.dashboard.with_user(self.reader)
        with self._superset() as post:
            token = dashboard.get_guest_token()
        self.assertEqual(token, "guest-token")
        login_call, csrf_call, guest_call = post.call_args_list
        self.assertEqual(
            login_call.args[1], "http://superset.test:8088/api/v1/security/login"
        )
        self.assertEqual(login_call.kwargs["json"]["username"], "service")
        self.assertEqual(
            csrf_call.args,
            ("GET", "http://superset.test:8088/api/v1/security/csrf_token/"),
        )
        self.assertEqual(guest_call.kwargs["headers"], {
            "Authorization": "Bearer service-token",
            "X-CSRFToken": "csrf-token",
            "Referer": "http://superset.test:8088",
        })
        payload = guest_call.kwargs["json"]
        self.assertEqual(
            payload["resources"],
            [{"type": "dashboard", "id": "11111111-2222-3333-4444-555555555555"}],
        )
        self.assertEqual(payload["user"]["username"], "odoo-%s" % self.reader.id)
        self.assertEqual(payload["rls"], [
            {"clause": "salesman_id = %s" % self.reader.id},
            {
                "dataset": 7,
                "clause": "company_id IN (%s) AND login = 'superset_reader'"
                          % self.env.company.id,
            },
        ])

    def test_text_values_are_quoted(self):
        self.reader.login = "o'reader"
        self.dashboard.rule_ids[1].clause = "login = {user_login}"
        with self._superset() as post:
            self.dashboard.with_user(self.reader).get_guest_token()
        rls = post.call_args_list[2].kwargs["json"]["rls"]
        self.assertEqual(rls[1]["clause"], "login = 'o''reader'")

    def test_user_outside_the_groups_gets_nothing(self):
        dashboard = self.dashboard.with_user(self.outsider)
        with self._superset() as post, self.assertRaises(AccessError):
            dashboard.get_guest_token()
        post.assert_not_called()
        with self.assertRaises(AccessError):
            dashboard.get_embed_config()

    def test_dashboard_without_groups_is_open_to_internal_users(self):
        self.dashboard.group_ids = False
        with self._superset():
            self.assertEqual(
                self.dashboard.with_user(self.outsider).get_guest_token(), "guest-token"
            )

    def test_embed_config(self):
        self.env.company.superset_public_url = "https://bi.example.com/"
        self.dashboard.show_filters = False
        config = self.dashboard.with_user(self.reader).get_embed_config()
        self.assertEqual(config["domain"], "https://bi.example.com")
        self.assertEqual(config["uuid"], self.dashboard.embed_uuid)
        self.assertTrue(config["ui_config"]["hideTitle"])
        self.assertFalse(config["ui_config"]["filters"]["visible"])
        self.env.company.superset_public_url = False
        config = self.dashboard.with_user(self.reader).get_embed_config()
        self.assertEqual(config["domain"], "http://superset.test:8088")

    def test_dashboard_follows_the_language_of_the_user(self):
        for lang, locale in (("en_US", "en"), ("it_IT", "it"), ("pt_BR", "pt_BR")):
            self.env["res.lang"]._activate_lang(lang)
            self.reader.lang = lang
            config = self.dashboard.with_user(self.reader).get_embed_config()
            self.assertEqual(config["ui_config"]["urlParams"], {"_l_": locale})

    def test_missing_settings(self):
        self.env.company.superset_password = False
        with self._superset() as post, self.assertRaises(UserError):
            self.dashboard.with_user(self.reader).get_guest_token()
        post.assert_not_called()

    def test_superset_failure_is_reported_without_details(self):
        failure = requests.ConnectionError("http://superset.test:8088 secret")
        with patch(REQUESTS, side_effect=failure), \
                mute_logger("odoo.addons.dub_reporting_superset.models.res_company"), \
                self.assertRaises(UserError) as error:
            self.dashboard.with_user(self.reader).get_guest_token()
        self.assertNotIn("secret", str(error.exception))

    def test_unknown_placeholder_is_rejected(self):
        for clause in ("x = {password}", "x = {user_id.real}", "x = {user_id!r}", "x = {"):
            with self.assertRaises(ValidationError, msg=clause):
                self.dashboard.rule_ids[0].clause = clause

    def test_readers_cannot_see_the_rules(self):
        with self.assertRaises(AccessError):
            self.dashboard.with_user(self.reader).rule_ids.mapped("clause")

    def test_menu_follows_the_dashboard(self):
        with self.assertRaises(UserError):
            self.dashboard.action_create_menu()
        self.dashboard.parent_menu_id = self.env["ir.ui.menu"].create({"name": "BI"})
        self.dashboard.action_create_menu()
        menu = self.dashboard.menu_id
        action = self.dashboard.action_id
        self.assertEqual(menu.groups_id, self.group)
        self.assertEqual(menu.action, action)
        self.assertEqual(action.tag, "dub_superset_dashboard")
        self.assertEqual(action.params, {"dashboard_id": self.dashboard.id})
        self.dashboard.write({"name": "Sales and margins", "group_ids": False})
        self.assertEqual(menu.name, "Sales and margins")
        self.assertFalse(menu.groups_id)
        self.dashboard.unlink()
        self.assertFalse(menu.exists())
        self.assertFalse(action.exists())
