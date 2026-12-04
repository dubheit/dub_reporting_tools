import base64
import http.client
import logging
import ssl
import struct
from urllib.parse import quote

from odoo import models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

IPP_VALIDATE_JOB = 0x0004
# seconds: the check must fail fast, never hang the print request
CHECK_TIMEOUT = 10
# encryption_policy values asking for TLS (HTTP_ENCRYPT_REQUIRED, _ALWAYS)
TLS_POLICIES = ("2", "3")


def _ipp_attribute(tag, name, value):
    name, value = name.encode(), value.encode()
    return (
        struct.pack(">BH", tag, len(name))
        + name
        + struct.pack(">H", len(value))
        + value
    )


class PrintingPrinter(models.Model):
    _inherit = "printing.printer"

    def print_document(self, report, content, *args, **print_opts):
        self.ensure_one()
        # Before the temporary file is written: a refused print leaves nothing
        # behind. Since 19.0 the print server comes with the CUPS backend
        # module, which this module does not depend on.
        if self.backend == "cups":
            self._dub_check_cups_credentials()
        return super().print_document(report, content, *args, **print_opts)

    def _dub_check_cups_credentials(self):
        """Raise a UserError when CUPS refuses the user and password of the server.

        With a refused password CUPS answers 401 and the CUPS library under
        pycups retries the request on its own, without end: the print request
        hangs until the worker is killed. Ask CUPS once, with a timeout and a
        Validate-Job (checked, no job created), before handing the file to
        pycups. Any other outcome (accepted, unreachable, unexpected answer)
        lets the print go on as before.
        """
        self.ensure_one()
        server = self.server_id
        if not (server.user and server.password):
            return
        try:
            status = self._dub_validate_job(server)
        except (OSError, http.client.HTTPException) as error:
            _logger.info(
                "Cannot check the credentials on CUPS server %s: %s",
                server.address,
                error,
            )
            return
        if status == 401:
            _logger.warning(
                "CUPS server %s refused the password of user %s",
                server.address,
                server.user,
            )
            raise UserError(
                self.env._(
                    "The print server %(server)s refused the password of user "
                    "%(user)s. Update it in the print server settings.",
                    server=server.name,
                    user=server.user,
                )
            )

    def _dub_validate_job(self, server):
        """HTTP status of an authenticated Validate-Job on this printer's queue."""
        path = "/printers/%s" % quote(self.system_name)
        body = (
            struct.pack(">BBHI", 2, 0, IPP_VALIDATE_JOB, 1)
            + b"\x01"  # operation attributes
            + _ipp_attribute(0x47, "attributes-charset", "utf-8")
            + _ipp_attribute(0x48, "attributes-natural-language", "en")
            + _ipp_attribute(
                0x45, "printer-uri", f"ipp://{server.address}:{server.port}{path}"
            )
            + _ipp_attribute(0x42, "requesting-user-name", server.user)
            + b"\x03"  # end of attributes
        )
        token = base64.b64encode(f"{server.user}:{server.password}".encode()).decode()
        headers = {"Content-Type": "application/ipp", "Authorization": f"Basic {token}"}
        tls = server.encryption_policy in TLS_POLICIES
        status = self._dub_post(server, path, body, headers, tls)
        if status == 426 and not tls:
            # Upgrade Required: the server wants TLS, as pycups would do
            status = self._dub_post(server, path, body, headers, True)
        return status

    def _dub_post(self, server, path, body, headers, tls):
        if tls:
            # CUPS certificates are usually self-signed: the CUPS library
            # accepts them (trust on first use), and so does this check
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            connection = http.client.HTTPSConnection(
                server.address, server.port, timeout=CHECK_TIMEOUT, context=context
            )
        else:
            connection = http.client.HTTPConnection(
                server.address, server.port, timeout=CHECK_TIMEOUT
            )
        try:
            connection.request("POST", path, body, headers)
            response = connection.getresponse()
            response.read()
            return response.status
        finally:
            connection.close()
