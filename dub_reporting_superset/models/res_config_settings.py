from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    superset_url = fields.Char(
        related="company_id.superset_url",
        readonly=False,
    )
    superset_public_url = fields.Char(
        related="company_id.superset_public_url",
        readonly=False,
    )
    superset_username = fields.Char(
        related="company_id.superset_username",
        readonly=False,
    )
    superset_password = fields.Char(
        related="company_id.superset_password",
        readonly=False,
    )
