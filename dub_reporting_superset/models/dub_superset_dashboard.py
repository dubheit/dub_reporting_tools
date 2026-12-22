from odoo import api, fields, models
from odoo.exceptions import UserError


def _sql_literal(value):
    """Render a Python value as a SQL literal: the row level security
    clauses are sent to Superset as plain text."""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (list, tuple)):
        return ", ".join(_sql_literal(item) for item in value) or "NULL"
    return "'%s'" % str(value or "").replace("'", "''")


class DubSupersetDashboard(models.Model):
    _name = "dub.superset.dashboard"
    _description = "Superset Dashboard"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    embed_uuid = fields.Char(
        string="Embedded ID",
        required=True,
        copy=False,
        help="ID shown by Superset in the \"Embed dashboard\" dialog.",
    )
    group_ids = fields.Many2many(
        comodel_name="res.groups",
        string="Groups",
        help="Groups allowed to open the dashboard. Leave empty to allow "
             "every internal user.",
    )
    rule_ids = fields.One2many(
        comodel_name="dub.superset.dashboard.rule",
        inverse_name="dashboard_id",
        string="Row Level Security",
        groups="base.group_system",
        copy=True,
    )
    hide_title = fields.Boolean(default=True)
    hide_tabs = fields.Boolean()
    hide_chart_controls = fields.Boolean()
    show_filters = fields.Boolean(default=True)
    expand_filters = fields.Boolean(default=True)
    parent_menu_id = fields.Many2one(
        comodel_name="ir.ui.menu",
        string="Parent Menu",
        ondelete="set null",
        copy=False,
    )
    menu_id = fields.Many2one(
        comodel_name="ir.ui.menu",
        string="Menu",
        readonly=True,
        ondelete="set null",
        copy=False,
    )
    action_id = fields.Many2one(
        comodel_name="ir.actions.client",
        string="Action",
        readonly=True,
        ondelete="set null",
        copy=False,
    )

    def write(self, vals):
        result = super().write(vals)
        if "name" in vals or "group_ids" in vals:
            for dashboard in self.filtered("menu_id"):
                dashboard.menu_id.sudo().write({
                    "name": dashboard.name,
                    "groups_id": [fields.Command.set(dashboard.group_ids.ids)],
                })
                dashboard.action_id.sudo().name = dashboard.name
        return result

    @api.ondelete(at_uninstall=True)
    def _unlink_menu(self):
        self.action_remove_menu()

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    def _get_client_action_values(self):
        self.ensure_one()
        return {
            "name": self.name,
            "tag": "dub_superset_dashboard",
            "params": {"dashboard_id": self.id},
        }

    def action_open(self):
        self.ensure_one()
        return dict(self._get_client_action_values(), type="ir.actions.client")

    def action_create_menu(self):
        for dashboard in self:
            if dashboard.menu_id:
                continue
            if not dashboard.parent_menu_id:
                raise UserError(self.env._(
                    "Choose the parent menu of the dashboard %s first.",
                    dashboard.name,
                ))
            action = self.env["ir.actions.client"].sudo().create(
                dashboard._get_client_action_values()
            )
            dashboard.action_id = action
            dashboard.menu_id = self.env["ir.ui.menu"].sudo().create({
                "name": dashboard.name,
                "parent_id": dashboard.parent_menu_id.id,
                "action": "ir.actions.client,%s" % action.id,
                "sequence": dashboard.sequence,
                "groups_id": [fields.Command.set(dashboard.group_ids.ids)],
            })

    def action_remove_menu(self):
        menus = self.menu_id
        actions = self.action_id
        menus.sudo().unlink()
        actions.sudo().unlink()

    # ------------------------------------------------------------------
    # Embedding
    # ------------------------------------------------------------------

    def get_embed_config(self):
        """Return what the web client needs to mount the dashboard."""
        self.ensure_one()
        self.check_access("read")
        company = self.company_id.sudo()
        url = company.superset_public_url or company.superset_url
        if not url:
            raise UserError(self.env._(
                "The Superset URL is not configured for the company %s.",
                company.name,
            ))
        return {
            "name": self.name,
            "uuid": self.embed_uuid,
            "domain": url.rstrip("/"),
            "ui_config": {
                "hideTitle": self.hide_title,
                "hideTab": self.hide_tabs,
                "hideChartControls": self.hide_chart_controls,
                "filters": {
                    "visible": self.show_filters,
                    "expanded": self.expand_filters,
                },
                # "_l_" is the request argument Superset reads the locale
                # from: the dashboard follows the language of the user.
                "urlParams": {"_l_": self._get_superset_locale()},
            },
        }

    def _get_superset_locale(self):
        """Return the Superset locale matching the language of the user.

        Superset names its locales by language, except for a few regional
        ones. A language it does not offer falls back to its default.
        """
        lang = self.env.user.lang or "en_US"
        if lang in ("pt_BR", "zh_TW"):
            return lang
        return lang.split("_")[0]

    def get_guest_token(self):
        """Return a Superset guest token limited to this dashboard and to
        the rows the current user may see."""
        self.ensure_one()
        self.check_access("read")
        user = self.env.user
        payload = {
            "user": {
                "username": "odoo-%s" % user.id,
                "first_name": user.name,
                "last_name": "",
            },
            "resources": [{"type": "dashboard", "id": self.embed_uuid}],
            "rls": self.sudo().rule_ids._render(self._get_rule_values(user)),
        }
        return self._request_guest_token(payload)

    def _get_rule_values(self, user):
        """Return the placeholders available in the row level security
        clauses, already rendered as SQL literals.

        Override to add placeholders: every value must go through
        ``_sql_literal``.
        """
        return {
            "user_id": _sql_literal(user.id),
            "user_login": _sql_literal(user.login),
            "partner_id": _sql_literal(user.partner_id.id),
            "company_id": _sql_literal(self.env.company.id),
            "company_ids": _sql_literal(self.env.companies.ids),
            "lang": _sql_literal(user.lang),
        }

    def _request_guest_token(self, payload):
        self.ensure_one()
        body = self.company_id._superset_api([
            ("POST", "/api/v1/security/guest_token/", payload),
        ])
        if not body.get("token"):
            raise UserError(self.env._(
                "Superset did not answer as expected. "
                "Check the server settings or try again later."
            ))
        return body["token"]
