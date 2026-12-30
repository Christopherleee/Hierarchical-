import unittest
from operator_report import render

class OperatorTest(unittest.TestCase):
    def test_no_account_connected_by_default(self):
        page=render()
        self.assertIn('"mode": "scenario"',page)
        self.assertNotIn("/*SNAPSHOT*/null",page)
        self.assertNotIn("fetch(",page)

    def test_totals_and_only_totals(self):
        self.assertIn('"hold": 2',render({"hold":2},"test"))
        for sample in [{"name":"X"},{"hold":-1},{"paid_review":True}]:
            with self.assertRaises(ValueError):
                render(sample)
