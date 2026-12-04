from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged

from ..models.ir_actions_report import java_date_pattern

POST = 'odoo.addons.dub_reporting_birt.models.ir_actions_report.requests.post'


@tagged('post_install', '-at_install')
class TestBirtLocaleParams(TransactionCase):
    """BIRT gets the language and formats of whoever prints."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('it_IT')
        cls.env.company.birt_base_url = 'http://birt:8080/birt'
        cls.report = cls.env['ir.actions.report'].create({
            'name': 'Locale test',
            'model': 'res.partner',
            'report_type': 'birt',
            'report_name': 'dub_reporting_birt.locale_test',
            'birt_template_mode': 'filesystem',
        })

    def _render(self, report=None, data=None):
        report = report or self.report
        response = MagicMock(content=b'%PDF-1.4')
        with patch(POST, return_value=response) as post:
            report._render_birt(report.report_name, [1], data=data)
        return post.call_args.kwargs['data']

    def test_java_date_pattern(self):
        for strftime, java in (
            ('%d/%m/%Y', 'dd/MM/yyyy'),
            ('%m/%d/%Y', 'MM/dd/yyyy'),
            ('%d.%m.%Y.', 'dd.MM.yyyy.'),
            ('%A %d %b %Y', 'EEEE dd MMM yyyy'),
            ('%Y年%m月%d日', 'yyyy年MM月dd日'),
            # letters and quotes are literal text for Java only when quoted
            ('%a, %Y.eko %bren %da', "EEE, yyyy'.eko 'MMM'ren 'dd'a'"),
            ("%d of %B, '%y", "dd' of 'MMMM, ''yy"),
            ('%H:%M:%S %p', 'HH:mm:ss a'),
            ('100%% %d', '100% dd'),
        ):
            self.assertEqual(java_date_pattern(strftime), java, strftime)

    def test_params_follow_the_language(self):
        Report = self.env['ir.actions.report']
        self.assertEqual(Report.with_context(lang='it_IT')._get_birt_locale_params(), {
            '__locale': 'it_IT',
            'thousands_sep': '.',
            'decimal_point': ',',
            'date_pattern': 'dd/MM/yyyy',
        })
        self.assertEqual(Report.with_context(lang='en_US')._get_birt_locale_params(), {
            '__locale': 'en_US',
            'thousands_sep': ',',
            'decimal_point': '.',
            'date_pattern': 'MM/dd/yyyy',
        })

    def test_without_context_language_the_user_one(self):
        user = self.env['res.users'].create({
            'name': 'Italian user', 'login': 'birt_locale_it', 'lang': 'it_IT',
        })
        Report = self.env['ir.actions.report'].with_user(user).with_context(lang=None)
        self.assertEqual(Report._get_birt_locale_params()['__locale'], 'it_IT')

    def test_render_sends_the_language_of_the_context(self):
        sent = self._render(self.report.with_context(lang='it_IT'))
        self.assertEqual(sent['__locale'], 'it_IT')
        self.assertEqual(sent['decimal_point'], ',')
        self.assertEqual(sent['thousands_sep'], '.')
        self.assertEqual(sent['date_pattern'], 'dd/MM/yyyy')
        self.assertEqual(sent['ids'], '1')

    def test_values_of_the_caller_win(self):
        report = self.report.with_context(lang='it_IT')
        sent = self._render(report, data={'date_pattern': 'yyyy', '__locale': 'de_DE'})
        self.assertEqual(sent['date_pattern'], 'yyyy')
        self.assertEqual(sent['__locale'], 'de_DE')
        self.assertEqual(sent['decimal_point'], ',')
        # wizards nest the report parameters under 'data'
        sent = self._render(report, data={'data': {'thousands_sep': ''}})
        self.assertEqual(sent['thousands_sep'], '')
        self.assertEqual(sent['__locale'], 'it_IT')
