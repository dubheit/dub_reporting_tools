import io
import os
from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged
from odoo.tests.common import _super_send
from odoo.tools.pdf import PdfFileReader, PdfFileWriter

REQUESTS = "odoo.addons.dub_reporting_carbone.models.ir_actions_report.requests"


def _pdf(pages):
    writer = PdfFileWriter()
    for __ in range(pages):
        writer.addBlankPage(width=100, height=100)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def _pages(content):
    return PdfFileReader(io.BytesIO(content)).getNumPages()


class CarbonePdfFlowCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({
            "carbone_api_url": "https://api.carbone.io",
            "carbone_access_token": "test-token",
        })
        cls.report = cls.env["ir.actions.report"].create({
            "name": "Partner sheet",
            "model": "res.partner",
            "report_type": "carbone",
            "report_name": "dub_reporting_carbone.test_pdf_flow",
            "carbone_report_type": "pdf",
            "carbone_use_html_template": True,
            "carbone_html_template": "<p>{d.name}</p>",
            "carbone_json_data": "{'name': object.name}",
        })
        cls.partners = cls.env["res.partner"].create([{"name": "One"}, {"name": "Two"}])


@tagged("post_install", "-at_install")
class TestCarbonePdfFlow(CarbonePdfFlowCase):
    """A Carbone report used where Odoo expects a QWeb PDF (sending an
    invoice, the portal) is rendered by Carbone, one document per record."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The page count tells which record a document belongs to
        cls.pages = {cls.partners[0].id: 1, cls.partners[1].id: 2}

    def setUp(self):
        super().setUp()
        self.rendered = []

        def render_carbone(report, report_ref, docids, data):
            self.rendered.append((list(docids), report.env.context.get("carbone_force_pdf")))
            return _pdf(sum(self.pages[res_id] for res_id in docids)), "pdf"

        patcher = patch.object(
            type(self.env["ir.actions.report"]),
            "_render_carbone",
            autospec=True,
            side_effect=render_carbone,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _render_pdf(self, res_ids):
        # Without force_report_rendering, tests get HTML instead of a PDF
        return self.env["ir.actions.report"].with_context(
            force_report_rendering=True
        )._render_qweb_pdf(self.report, res_ids)

    def test_one_document_per_record(self):
        content, report_type = self._render_pdf(self.partners.ids)
        self.assertEqual(report_type, "pdf")
        self.assertEqual(_pages(content), 3)
        self.assertEqual(self.rendered, [([res_id], True) for res_id in self.partners.ids])

    def test_streams_by_record(self):
        streams = self.env["ir.actions.report"]._render_qweb_pdf_prepare_streams(
            self.report, {}, res_ids=self.partners.ids
        )
        self.assertEqual(
            {res_id: _pages(data["stream"].getvalue()) for res_id, data in streams.items()},
            self.pages,
        )

    def test_attachment_saved_and_reused(self):
        self.report.write({"attachment": "'sheet-%s.pdf' % object.id", "attachment_use": True})
        partner = self.partners[1]
        self._render_pdf(partner.ids)
        attachment = self.env["ir.attachment"].search([
            ("res_model", "=", "res.partner"),
            ("res_id", "=", partner.id),
            ("name", "=", f"sheet-{partner.id}.pdf"),
        ])
        self.assertEqual(_pages(attachment.raw), 2)

        self.rendered.clear()
        content, __ = self._render_pdf(partner.ids)
        self.assertFalse(self.rendered, "the saved attachment is reused")
        # raw is a lazy file from Odoo 20.0
        self.assertEqual(content, bytes(attachment.raw))

    def test_same_record_twice(self):
        partner = self.partners[1]
        content, __ = self._render_pdf([partner.id, partner.id])
        self.assertEqual(_pages(content), 4)
        self.assertEqual(self.rendered, [([partner.id], True)], "rendered once")


@tagged("post_install", "-at_install")
class TestCarboneForcedPdf(CarbonePdfFlowCase):
    """The PDF flow needs a PDF at once: a report with another output format
    or in asynchronous mode is converted to PDF and rendered synchronously."""

    def test_forced_pdf_and_sync(self):
        self.report.write({"carbone_report_type": "png", "carbone_rendering_mode": "async"})
        posted = []

        def post(url, **kwargs):
            posted.append((url, kwargs.get("json")))
            response = MagicMock(status_code=200)
            if "/render/" in url:
                response.json.return_value = {"success": True, "data": {"renderId": "render.pdf"}}
            else:
                response.json.return_value = {"success": True, "data": {"templateId": "template"}}
            return response

        with (
            patch(f"{REQUESTS}.post", side_effect=post),
            patch(f"{REQUESTS}.get", return_value=MagicMock(status_code=200, content=_pdf(1))),
            patch.object(
                type(self.env["ir.actions.report"]),
                "_render_carbone_async",
                side_effect=AssertionError("the PDF flow must not render asynchronously"),
            ),
        ):
            content = self.report._carbone_render_pdf(self.partners[0].ids)

        self.assertEqual(_pages(content), 1)
        render_payloads = [payload for url, payload in posted if "/render/" in url]
        self.assertEqual([payload["convertTo"] for payload in render_payloads], ["pdf"])
        # The report itself keeps its own format outside the PDF flow
        self.assertEqual(self.report._carbone_output_format(), "png")


@tagged("post_install", "-at_install")
class TestCarbonePdfFlowLive(CarbonePdfFlowCase):
    """The PDF flow against the real Carbone API, when CARBONE_TEST_API_KEY is set."""

    def setUp(self):
        super().setUp()
        api_key = os.environ.get("CARBONE_TEST_API_KEY")
        if not api_key:
            self.skipTest("CARBONE_TEST_API_KEY not set, skipping live API tests")
        self.env.company.carbone_access_token = api_key

    @staticmethod
    def _allow_external(s, r, **kw):
        return _super_send(s, r, **kw)

    def test_live_pdf_flow(self):
        with patch.object(type(self), "_request_handler", self._allow_external):
            content, report_type = self.env["ir.actions.report"].with_context(
                force_report_rendering=True
            )._render_qweb_pdf(self.report, self.partners.ids)
        self.assertEqual(report_type, "pdf")
        self.assertEqual(_pages(content), 2)
        reader = PdfFileReader(io.BytesIO(content))
        self.assertIn("One", reader.pages[0].extract_text())
        self.assertIn("Two", reader.pages[1].extract_text())
