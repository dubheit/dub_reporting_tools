from odoo import models


class PrintingPrinter(models.Model):
    _inherit = "printing.printer"

    def print_document(self, report, content, **print_opts):
        self.ensure_one()
        # before the temporary file is written: a refused print leaves nothing behind
        self.server_id._dub_check_credentials(self.system_name)
        return super().print_document(report, content, **print_opts)
