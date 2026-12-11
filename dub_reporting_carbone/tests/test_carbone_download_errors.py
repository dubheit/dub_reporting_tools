import html
import json
from unittest.mock import patch

from odoo import http
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

CONTROLLER_LOGGER = "odoo.addons.dub_reporting_carbone.controllers.report"


@tagged("post_install", "-at_install")
class TestCarboneDownloadErrors(HttpCase):
    """An error raised while a Carbone report renders reaches the client as for the
    other reports: a JSON error in the body, so a UserError shows its own message
    instead of a generic server error."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["ir.actions.report"].create({
            "name": "Download errors",
            "model": "res.partner",
            "report_type": "carbone",
            "report_name": "dub_reporting_carbone.test_download_errors",
        })
        cls.partner = cls.env["res.partner"].create({"name": "Download errors"})

    def _download(self):
        self.authenticate("admin", "admin")
        url = "/report/carbone/%s/%s" % (self.report.report_name, self.partner.id)
        return self.url_open("/report/download", data={
            "data": json.dumps([url, "carbone"]),
            "context": json.dumps({}),
            "token": "dummy",
            "csrf_token": http.Request.csrf_token(self),
        })

    def test_user_error_keeps_its_message(self):
        render = patch.object(
            type(self.env["ir.actions.report"]), "_render_carbone",
            side_effect=UserError("Nothing to print"))
        with render, mute_logger(CONTROLLER_LOGGER):
            response = self._download()
        # what the client reads as an error (web/core/network/download.js): status 200,
        # text/html and no file name, with the JSON error as the body
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/html"))
        self.assertNotIn("Content-Disposition", response.headers)
        error = json.loads(html.unescape(response.text))
        self.assertEqual(error["data"]["name"], "odoo.exceptions.UserError")
        self.assertEqual(error["data"]["message"], "Nothing to print")

    def test_rendered_report_is_downloaded(self):
        render = patch.object(
            type(self.env["ir.actions.report"]), "_render_carbone",
            return_value=(b"%PDF-1.4 report", "pdf"))
        with render:
            response = self._download()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"%PDF-1.4 report")
        self.assertIn("Download%20errors.pdf", response.headers["Content-Disposition"])
