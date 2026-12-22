{
    "name": "Reporting Tools - Superset",
    "version": "18.0.1.0.0",
    "category": "Tools",
    "summary": "Apache Superset dashboards embedded in Odoo",
    "author": "Dubhe Srls",
    "website": "https://dubhe.it",
    "description": """
Apache Superset Embedded Dashboards
===================================

Open Apache Superset dashboards inside the Odoo web client.

Features:
---------
* Dashboards registered in Odoo and opened from any menu
* Access by Odoo groups, no Superset account for the users
* Row level security clauses computed for the user who opens the dashboard
* Field labels of an Odoo model sent to the columns of a dataset
* Guest tokens requested by the Odoo server: the service account never
  reaches the browser

Requirements:
-------------
* dub_reporting_base module
* Apache Superset 6.1 or later with the EMBEDDED_SUPERSET feature flag
    """,
    "depends": ["dub_reporting_base"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.model.access.csv",
        "security/dub_reporting_superset_security.xml",
        "views/dub_superset_dashboard_views.xml",
        "views/dub_superset_dataset_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "dub_reporting_superset/static/src/superset_dashboard/*",
        ],
    },
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
