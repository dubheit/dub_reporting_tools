import logging

from odoo import models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval, time

_logger = logging.getLogger(__name__)


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def _dub_carbone_server_backends(self):
        """Printer backends that print from the server.

        Since 19.0 the OCA module only dispatches to a backend module. CUPS
        and WebSocket print the document the server hands them; QZ Tray
        prints from the browser on QWeb reports only, and the "base" backend
        prints nothing at all.
        """
        return ("cups", "websocket")

    def _dub_check_carbone_printable(self, record_ids):
        """Raise a UserError when this Carbone report cannot go to a printer."""
        self.ensure_one()
        if not record_ids:
            raise UserError(self.env._("Nothing to print: no records selected."))
        if (self.carbone_report_type or "pdf") != "pdf":
            raise UserError(
                self.env._(
                    "Only PDF Carbone reports can be sent to a printer "
                    "(report %(name)s produces %(format)s).",
                    name=self.name,
                    format=(self.carbone_report_type or "").upper(),
                )
            )
        if self.carbone_rendering_mode == "async":
            raise UserError(
                self.env._(
                    "Asynchronous Carbone reports cannot be sent to a printer "
                    "(report %(name)s).",
                    name=self.name,
                )
            )
        if len(record_ids) > 1 and self.carbone_batch_output == "zip":
            raise UserError(
                self.env._(
                    "Report %(name)s produces a ZIP for several records "
                    "and cannot be sent to a printer.",
                    name=self.name,
                )
            )

    def _dub_check_carbone_printer(self, printer):
        """Raise a UserError when ``printer`` cannot receive a Carbone report."""
        if printer and printer.backend not in self._dub_carbone_server_backends():
            backend = dict(
                printer._fields["backend"]._description_selection(self.env)
            ).get(printer.backend, printer.backend)
            raise UserError(
                self.env._(
                    "Carbone reports can be sent only to printers that print "
                    "from the server, such as CUPS or WebSocket printers. "
                    "Printer %(printer)s uses %(backend)s.",
                    printer=printer.name,
                    backend=backend,
                )
            )

    def print_document_client_action(self, record_ids, data=None):
        if self.report_type == "carbone":
            self.ensure_one()
            try:
                self._dub_check_carbone_printable(record_ids)
                self._dub_check_carbone_printer(self.behaviour().get("printer"))
            except UserError as e:
                # The base implementation swallows every error (or prints in a
                # thread): tell the client to download instead of a printer
                # failure.
                return {"download": True, "message": str(e)}
        return super().print_document_client_action(record_ids, data=data)

    def print_document(self, record_ids, data=None):
        if self.report_type != "carbone":
            return super().print_document(record_ids, data=data)
        self.ensure_one()
        self._dub_check_carbone_printable(record_ids)
        # Resolve the printer before rendering so that a missing printer
        # never triggers a call to the Carbone API.
        behaviour = self.behaviour()
        printer = behaviour.pop("printer", None)
        if not printer:
            raise UserError(self.env._("No printer configured to print this report."))
        self._dub_check_carbone_printer(printer)
        document, __ = self.with_context(
            must_skip_send_to_printer=True
        )._render_carbone(self.report_name, list(record_ids), data or {})
        # Duplicated from the base printing module on purpose: reusing it would
        # require mutating its process-wide REPORT_TYPES dict.
        title = self._dub_carbone_print_title(record_ids)
        behaviour["title"] = title
        behaviour["res_ids"] = record_ids
        # The document is a PDF: the backends know it as "qweb-pdf" (the
        # WebSocket backend forwards it to the print agent as the file type).
        return printer.print_document(
            self, document, doc_format="qweb-pdf", **behaviour
        )

    def _dub_carbone_print_title(self, record_ids):
        """Return the print job title (same rules as the base printing module)."""
        if self.print_report_name:
            try:
                names = [
                    safe_eval(self.print_report_name, {"object": obj, "time": time})
                    for obj in self.env[self.model].browse(record_ids)
                ]
            except Exception:
                _logger.warning(
                    "Cannot evaluate print_report_name of report %s",
                    self.report_name,
                    exc_info=True,
                )
                return self.report_name
            title = " ".join(names)
            if len(title) > 80:
                title = title[:80] + "…"
            return title
        return self.report_name
