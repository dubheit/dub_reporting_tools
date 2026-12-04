import io
import os
from unittest.mock import patch

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import _super_send
from odoo.tools.pdf import PdfFileReader

from odoo.addons.dub_reporting_carbone.models.ir_actions_report import section_subtotal


class QuoteSectionsCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        product = cls.env["product.product"].create({"name": "Desk", "taxes_id": False})
        cls.order = cls.env["sale.order"].create({
            "partner_id": cls.env["res.partner"].create({"name": "Customer"}).id,
            "order_line": [
                Command.create({"sequence": sequence, **values})
                for sequence, values in enumerate([
                    {"display_type": "line_section", "name": "Workstations"},
                    {"product_id": product.id, "product_uom_qty": 2, "price_unit": 150.0},
                    {"product_id": product.id, "product_uom_qty": 4, "price_unit": 120.0},
                    {"display_type": "line_section", "name": "Storage"},
                    {"product_id": product.id, "product_uom_qty": 3, "price_unit": 45.0},
                    {"display_type": "line_note", "name": "Delivered assembled."},
                ], start=1)
            ],
        })
        cls.product = product
        cls.report = cls.env.ref("dub_reporting_carbone_demo.report_quote_sections_carbone")


@tagged("post_install", "-at_install")
class TestSectionSubtotal(QuoteSectionsCase):
    """section_subtotal() gives report data the amount of each section, which
    Odoo prints in its own reports but does not store."""

    def test_section_subtotal(self):
        workstations, desk, __, storage, __, note = self.order.order_line
        self.assertEqual(section_subtotal(workstations), 780.0, "up to the next section")
        self.assertEqual(section_subtotal(storage), 135.0, "the note adds nothing")
        self.assertEqual(section_subtotal(desk), 300.0, "other lines give their own amount")
        self.assertEqual(section_subtotal(note), 0.0)
        self.assertEqual(section_subtotal(workstations, "product_uom_qty"), 6.0)

    def test_order_of_the_lines(self):
        # A line added last but moved into the first section belongs to it
        self.order.order_line = [Command.create({
            "sequence": 2, "product_id": self.product.id,
            "product_uom_qty": 1, "price_unit": 20.0,
        })]
        workstations = self.order.order_line.filtered(lambda line: line.name == "Workstations")
        self.assertEqual(section_subtotal(workstations), 800.0)

    def test_invoice_sections(self):
        if not self.env["account.journal"].search([
            ("type", "=", "sale"), ("company_id", "=", self.env.company.id),
        ], limit=1):
            self.skipTest("no sale journal: install a chart of accounts")
        invoice = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.order.partner_id.id,
            "invoice_line_ids": [
                Command.create({"sequence": sequence, **values})
                for sequence, values in enumerate([
                    {"display_type": "line_section", "name": "Workstations"},
                    {"product_id": self.product.id, "quantity": 2, "price_unit": 150.0, "tax_ids": False},
                    {"display_type": "line_section", "name": "Storage"},
                    {"product_id": self.product.id, "quantity": 3, "price_unit": 45.0, "tax_ids": False},
                ], start=1)
            ],
        })
        workstations, __, storage, __ = invoice.invoice_line_ids.sorted("sequence")
        self.assertEqual(section_subtotal(workstations), 300.0)
        self.assertEqual(section_subtotal(storage), 135.0)

    def test_report_data(self):
        payload = self.report._prepare_render_payload(self.order)
        self.assertEqual(
            [(line["type"], line["subtotal"]) for line in payload["data"]["lines"]],
            [
                ("line_section", 780.0),
                ("product", 300.0),
                ("product", 480.0),
                ("line_section", 135.0),
                ("product", 135.0),
                ("line_note", 0.0),
            ],
        )


@tagged("post_install", "-at_install")
class TestQuoteSectionsLive(QuoteSectionsCase):
    """The Quote by Section report against the real Carbone API, when
    CARBONE_TEST_API_KEY is set."""

    def setUp(self):
        super().setUp()
        api_key = os.environ.get("CARBONE_TEST_API_KEY")
        if not api_key:
            self.skipTest("CARBONE_TEST_API_KEY not set, skipping live API tests")
        self.env.company.write({
            "carbone_api_url": "https://api.carbone.io",
            "carbone_access_token": api_key,
        })

    @staticmethod
    def _allow_external(s, r, **kw):
        return _super_send(s, r, **kw)

    def test_live_quote_sections(self):
        with patch.object(type(self), "_request_handler", self._allow_external):
            content, __ = self.report._render_carbone(self.report, self.order.ids, {})
        text = PdfFileReader(io.BytesIO(content)).pages[0].extract_text()
        for expected in ("Workstations", "780.00", "Storage", "135.00"):
            self.assertIn(expected, text)
