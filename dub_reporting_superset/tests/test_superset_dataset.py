from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged

REQUESTS = "odoo.addons.dub_reporting_superset.models.res_company.requests.Session.request"


@tagged("post_install", "-at_install")
class TestSupersetDataset(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({
            "superset_url": "http://superset.test:8088",
            "superset_username": "service",
            "superset_password": "secret",
        })
        cls.dataset = cls.env["dub.superset.dataset"].create({
            "name": "Partners",
            "dataset": 12,
            "model_id": cls.env.ref("base.model_res_partner").id,
            "lang": "en_US",
        })

    def _response(self, body):
        response = MagicMock()
        response.json.return_value = body
        return response

    def test_labels_of_matching_columns_are_sent(self):
        columns = [
            {"id": 1, "column_name": "vat", "verbose_name": None,
             "filterable": True, "changed_on": "ignored"},
            {"id": 2, "column_name": "year_label", "verbose_name": "Year",
             "filterable": False},
        ]
        login = {"access_token": "service-token"}
        responses = [
            self._response(login), self._response({"result": {"columns": columns}}),
            self._response(login), self._response({"result": "csrf-token"}),
            self._response({"id": 12}),
        ]
        with patch(REQUESTS, side_effect=responses) as request:
            self.dataset.action_sync_labels()
        read, write = request.call_args_list[1], request.call_args_list[4]
        self.assertEqual(read.args, ("GET", "http://superset.test:8088/api/v1/dataset/12"))
        self.assertEqual(write.args, ("PUT", "http://superset.test:8088/api/v1/dataset/12"))
        label = self.env["res.partner"].fields_get(["vat"])["vat"]["string"]
        self.assertEqual(write.kwargs["json"], {"columns": [
            {"id": 1, "column_name": "vat", "verbose_name": label, "filterable": True},
            {"id": 2, "column_name": "year_label", "verbose_name": "Year",
             "filterable": False},
        ]})
        self.assertEqual(self.dataset.synced_columns, "vat")
        self.assertTrue(self.dataset.last_sync)
