# Copyright 2026 Jarsa
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account_payment_order.tests.test_payment_order_outbound import (
    TestPaymentOrderOutboundBase,
)


@tagged("-at_install", "post_install")
class TestAccountPaymentOrderLayout(TestPaymentOrderOutboundBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.layout = cls.env["account.payment.mode.layout"].create(
            {
                "name": "Test layout",
                "code": "TEST",
                "separator": "|",
                "characters_to_remove": "-",
                "print_file_name": "'payments.txt'",
                "header_line_ids": [
                    Command.create(
                        {"name": "Header", "usage": "header", "value_length": 3}
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Amount",
                            "usage": "line",
                            "value_length": 8,
                            "infill": "0",
                            "code": "result = '%.2f' % line.amount",
                        }
                    ),
                    Command.create(
                        {
                            "name": "Partner",
                            "usage": "line",
                            "value_length": 6,
                            "alignment": "left",
                            "code": "result = line.partner_id.name",
                        }
                    ),
                ],
                "footer_line_ids": [
                    Command.create(
                        {
                            "name": "Footer",
                            "usage": "footer",
                            "value_length": 4,
                            "code": "result = 'E-ND'",
                        }
                    )
                ],
            }
        )
        cls.mode.layout_id = cls.layout

    def _get_open_order(self):
        self.invoice.action_post()
        self.invoice.create_account_payment_line()
        order = self.env["account.payment.order"].search(self.domain)
        order.journal_id = self.bank_journal
        order.draft2open()
        return order

    def test_generate_payment_file(self):
        order = self._get_open_order()
        content, filename = order.generate_payment_file()
        self.assertEqual(filename, "payments.txt")
        self.assertEqual(content, b"   \n00115.00|Test P\n END")

    def test_generate_payment_file_error(self):
        self.layout.line_ids[0].code = "error = 'Missing data'"
        order = self._get_open_order()
        with self.assertRaisesRegex(UserError, "Missing data"):
            order.generate_payment_file()

    def test_without_layout(self):
        self.mode.layout_id = False
        order = self._get_open_order()
        self.assertEqual(order.generate_payment_file(), (False, False))

    def test_header_and_footer_errors(self):
        self.layout.header_line_ids.code = "error = 'Bad header'"
        self.layout.footer_line_ids.code = "error = 'Bad footer'"
        order = self._get_open_order()
        with self.assertRaisesRegex(UserError, "Bad footer\nBad header"):
            order.generate_payment_file()

    def test_open2generated(self):
        order = self._get_open_order()
        action = order.open2generated()
        attachment = self.env["ir.attachment"].browse(action["res_id"])
        self.assertEqual(attachment.name, "payments.txt")
        self.assertEqual(attachment.raw.content, b"   \n00115.00|Test P\n END")
        self.assertEqual(order.state, "generated")

    def test_non_ascii_value(self):
        self.partner.name = "Peña"
        self.layout.line_ids[0].code = "error = 'Missing data'"
        order = self._get_open_order()
        with self.assertRaises(UserError) as error:
            order.generate_payment_file()
        message = error.exception.args[0]
        self.assertIn("Missing data", message)
        self.assertIn(
            f"{order.payment_ids.display_name}, column Partner: the payment file"
            " only accepts ASCII characters, remove or replace ñ.",
            message,
        )

    def test_non_ascii_separator(self):
        self.layout.separator = "¦"
        order = self._get_open_order()
        with self.assertRaisesRegex(UserError, "must be an ASCII character"):
            order.generate_payment_file()

    def test_print_file_name_constraint(self):
        # Valid statement but invalid expression: only fails in eval mode, the
        # mode used to evaluate print_file_name.
        with self.assertRaises(ValidationError):
            self.layout.print_file_name = "x = 1"

    def test_infill_constraint(self):
        with self.assertRaises(ValidationError):
            self.layout.line_ids[0].infill = "00"
