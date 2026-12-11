import io
import json

from odoo.tests import TransactionCase, tagged
from odoo.tools.pdf import PdfFileReader, PdfFileWriter


def _pdf(pages):
    writer = PdfFileWriter()
    for __ in range(pages):
        writer.addBlankPage(width=595, height=842)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


@tagged("post_install", "-at_install")
class TestReportOverlay(TransactionCase):
    """The column overlay draws vector lines on every page of the PDF, with
    the PDF library Odoo uses (PyPDF2 or pypdf)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["ir.actions.report"].create({
            "name": "Overlay",
            "model": "res.partner",
            "report_name": "dub_reporting_base.test_overlay",
        })

    def _page_contents(self, content):
        reader = PdfFileReader(io.BytesIO(content))
        return [page.get_contents().get_data() for page in reader.pages]

    def test_lines_on_every_page(self):
        self.report.report_overlay = json.dumps(
            {"x_mm": [10, 100], "top_mm": 20, "bottom_mm": 280, "h_mm": [30], "close_line": True}
        )
        content = self.report._apply_report_overlay(_pdf(2))
        contents = self._page_contents(content)
        self.assertEqual(len(contents), 2)
        for data in contents:
            # two columns, the closing line and the header line
            self.assertEqual(data.count(b" l"), 4)

    def test_no_overlay(self):
        source = _pdf(1)
        for config in (False, "not json", json.dumps({"x_mm": []})):
            self.report.report_overlay = config
            self.assertEqual(self.report._apply_report_overlay(source), source)
