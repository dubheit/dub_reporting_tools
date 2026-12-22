from odoo import api, fields, models

# Column properties Superset expects back when the columns are updated
COLUMN_KEYS = (
    "id", "column_name", "verbose_name", "description", "expression", "type",
    "is_dttm", "filterable", "groupby", "is_active", "python_date_format",
)


class DubSupersetDataset(models.Model):
    _name = "dub.superset.dataset"
    _description = "Superset Dataset"
    _order = "name"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    dataset = fields.Integer(
        string="Superset Dataset ID",
        required=True,
        help="Numeric ID of the dataset in Superset.",
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
        help="Odoo model the dataset reads. The columns named like one of "
             "its fields take the label of the field.",
    )
    lang = fields.Selection(
        selection="_get_lang_selection",
        string="Language",
        required=True,
        default=lambda self: self.env.lang or "en_US",
        help="Language of the labels sent to Superset.",
    )
    last_sync = fields.Datetime(string="Last Synchronization", readonly=True)
    synced_columns = fields.Char(readonly=True)

    @api.model
    def _get_lang_selection(self):
        return self.env["res.lang"].get_installed()

    def _get_column_labels(self):
        """Return the label of each field of the model, by field name."""
        self.ensure_one()
        model = self.env[self.model_id.model].with_context(lang=self.lang)
        return {
            name: description["string"]
            for name, description in model.fields_get(attributes=["string"]).items()
        }

    def action_sync_labels(self):
        for dataset in self:
            labels = dataset._get_column_labels()
            path = "/api/v1/dataset/%s" % dataset.dataset
            body = dataset.company_id._superset_api([("GET", path, None)])
            columns = []
            synced = []
            for column in body["result"]["columns"]:
                values = {key: column[key] for key in COLUMN_KEYS if key in column}
                label = labels.get(column["column_name"])
                if label:
                    values["verbose_name"] = label
                    synced.append(column["column_name"])
                columns.append(values)
            dataset.company_id._superset_api([("PUT", path, {"columns": columns})])
            dataset.write({
                "last_sync": fields.Datetime.now(),
                "synced_columns": ", ".join(synced),
            })
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("The labels were sent to Superset."),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }
