import base64
from unittest import SkipTest, mock

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger

PRINTER_MODULE = "odoo.addons.dub_reporting_carbone_printer.models.printing_printer"


@tagged("post_install", "-at_install")
class TestPrinterCredentials(TransactionCase):
    """A password refused by CUPS stops the print at once. Left to pycups, the
    CUPS library retries the refused request without end and the worker hangs
    until it is killed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "printing.server" not in cls.env:
            raise SkipTest("needs the CUPS backend (base_report_to_printer_cups)")
        cls.server = cls.env["printing.server"].create(
            {
                "name": "CUPS",
                "address": "cups.example.com",
                "port": 631,
                "user": "printer",
                "password": "secret",
                "encryption_policy": "2",
            }
        )
        cls.printer = cls.env["printing.printer"].create(
            {
                "name": "Label printer",
                "backend": "cups",
                "server_id": cls.server.id,
                "system_name": "Label_PDF",
                "status": "available",
            }
        )

    def setUp(self):
        super().setUp()
        # stands in for CUPS: the base module removes the temporary file
        patcher = mock.patch.object(
            type(self.env["printing.printer"]), "print_file", return_value=True
        )
        self.print_file = patcher.start()
        self.addCleanup(patcher.stop)

    def _cups_answers(self, *statuses, scheme="HTTPSConnection"):
        """Mock the connections of the check: each one answers the next status."""
        connections = []
        for status in statuses:
            connection = mock.Mock()
            connection.getresponse.return_value = mock.Mock(status=status)
            connections.append(connection)
        patcher = mock.patch(f"http.client.{scheme}", side_effect=connections)
        connection_class = patcher.start()
        self.addCleanup(patcher.stop)
        return connection_class, connections

    def test_refused_password_stops_the_print(self):
        self._cups_answers(401)
        with mute_logger(PRINTER_MODULE), self.assertRaises(UserError):
            self.printer.print_document(None, b"%PDF-1.4 label")
        self.print_file.assert_not_called()

    def test_accepted_password_prints(self):
        connection_class, (connection,) = self._cups_answers(200)
        self.printer.print_document(None, b"%PDF-1.4 label")
        self.print_file.assert_called_once()
        self.assertEqual(connection_class.call_args.args, ("cups.example.com", 631))
        method, path, body, headers = connection.request.call_args.args
        self.assertEqual((method, path), ("POST", "/printers/Label_PDF"))
        # Validate-Job: CUPS checks the request and creates no job
        self.assertEqual(body[2:4], b"\x00\x04")
        self.assertIn(b"ipp://cups.example.com:631/printers/Label_PDF", body)
        token = base64.b64encode(b"printer:secret").decode()
        self.assertEqual(headers["Authorization"], f"Basic {token}")

    def test_no_password_no_check(self):
        self.server.password = False
        connection_class, __ = self._cups_answers()
        self.printer.print_document(None, b"%PDF-1.4 label")
        connection_class.assert_not_called()
        self.print_file.assert_called_once()

    def test_unreachable_server_prints_as_before(self):
        __, (connection,) = self._cups_answers(200)
        connection.request.side_effect = OSError("unreachable")
        with mute_logger(PRINTER_MODULE):
            self.printer.print_document(None, b"%PDF-1.4 label")
        # pycups reports the connection problem as before
        self.print_file.assert_called_once()

    def test_plain_http_upgraded_to_tls_on_request(self):
        self.server.encryption_policy = "0"
        http_class, __ = self._cups_answers(426, scheme="HTTPConnection")
        https_class, __ = self._cups_answers(401)
        with mute_logger(PRINTER_MODULE), self.assertRaises(UserError):
            self.printer.print_document(None, b"%PDF-1.4 label")
        http_class.assert_called_once()
        https_class.assert_called_once()
        self.print_file.assert_not_called()

    def test_other_backends_not_checked(self):
        self.printer.backend = "base"
        connection_class, __ = self._cups_answers()
        self.printer.print_document(None, b"%PDF-1.4 label")
        connection_class.assert_not_called()
