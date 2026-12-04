{
    "name": "Reporting Tools - Carbone Demo",
    "version": "18.0.1.1.0",
    "category": "Reporting",
    "summary": "Demo Carbone reports for invoices and sales orders",
    "author": "Dubhe Srls",
    "website": "https://dubhe.it",
    "description": """
Carbone Demo Reports
=====================

Demo reports using Carbone.io templates from https://carbone.io/examples/

Includes:
- Invoice Simple (account.move)
- Quote with Datasheet (sale.order)
- Quote by Section (sale.order), with section subtotals

Templates are provided by CarboneIO SAS as open examples.
    """,
    "depends": [
        "dub_reporting_carbone",
        "account",
        "sale",
    ],
    "data": [
        "reports/report.xml",
    ],
    "demo": [
        "demo/sale_order_sections.xml",
    ],
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
