from psycopg2 import IntegrityError

from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestCarboneTranslation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["ir.actions.report"].create({
            "name": "Translation keys",
            "model": "res.partner",
            "report_type": "carbone",
            "report_name": "dub_reporting_carbone.test_translation_keys",
        })

    def _key(self, report, key="greeting"):
        return self.env["carbone.translation"].create({
            "report_id": report.id,
            "key": key,
            "value": "Hello",
        })

    def test_key_unique_per_report(self):
        # Odoo 19 ignores _sql_constraints: the constraint must be declared
        # with models.Constraint to exist at all.
        self._key(self.report)
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            self._key(self.report)
            self.env.flush_all()

    def test_same_key_on_another_report(self):
        other = self.report.copy({
            "report_name": "dub_reporting_carbone.test_translation_keys_other",
        })
        self._key(self.report)
        self._key(other)
        self.env.flush_all()
