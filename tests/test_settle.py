import io
import os
import sys
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import settle  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "trip.csv")


def rows(text):
    return settle.read_rows(io.StringIO(text))


class MoneyTests(unittest.TestCase):
    def test_to_cents(self):
        self.assertEqual(settle.to_cents("12.5"), 1250)
        self.assertEqual(settle.to_cents("1,200.005"), 120001)
        with self.assertRaises(settle.ExpenseError):
            settle.to_cents("abc")
        with self.assertRaises(settle.ExpenseError):
            settle.to_cents("-1")

    def test_fmt(self):
        self.assertEqual(settle.fmt(-1234, "$"), "-$12.34")
        self.assertEqual(settle.fmt(5), "0.05")

    def test_split_keeps_every_cent(self):
        owed = settle.split(1000, {"a": 1, "b": 1, "c": 1})
        self.assertEqual(sum(owed.values()), 1000)
        self.assertEqual(owed, {"a": 334, "b": 333, "c": 333})

    def test_split_weights(self):
        self.assertEqual(settle.split(900, {"a": 2, "b": 1}), {"a": 600, "b": 300})


class SettleTests(unittest.TestCase):
    def test_simple_pair(self):
        b = settle.compute_balances(rows("payer,amount,participants\nana,10,ana;ben\n"))
        self.assertEqual(b, {"ana": 500, "ben": -500})
        self.assertEqual(settle.settle(b), [("ben", "ana", 500)])

    def test_everyone_star_includes_all_people(self):
        b = settle.compute_balances(rows(
            "payer,amount,participants\nana,30,*\nben,0,cara\n"))
        self.assertEqual(b, {"ana": 2000, "ben": -1000, "cara": -1000})

    def test_balances_sum_to_zero_and_transfers_settle(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            b = settle.compute_balances(settle.read_rows(fh))
        self.assertEqual(sum(b.values()), 0)
        transfers = settle.settle(b)
        self.assertLessEqual(len(transfers), len(b) - 1)
        after = dict(b)
        for frm, to, amt in transfers:
            self.assertGreater(amt, 0)
            after[frm] += amt
            after[to] -= amt
        self.assertTrue(all(v == 0 for v in after.values()))

    def test_already_even(self):
        self.assertEqual(settle.settle({"a": 0, "b": 0}), [])

    def test_bad_row_reports_line(self):
        with self.assertRaisesRegex(settle.ExpenseError, "row 3"):
            settle.compute_balances(rows("payer,amount,participants\na,1,b\na,x,b\n"))

    def test_missing_header(self):
        with self.assertRaises(settle.ExpenseError):
            rows("who,how much\na,1\n")


class CliTests(unittest.TestCase):
    def test_cli_text_and_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(settle.main([EXAMPLE, "--symbol", "$"]), 0)
        self.assertIn("Transfers:", buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(settle.main([EXAMPLE, "--json"]), 0)
        self.assertIn('"transfers"', buf.getvalue())


if __name__ == "__main__":
    unittest.main()
