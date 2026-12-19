#!/usr/bin/env python3
"""expense-settler: turn a CSV of shared expenses into a short list of payments.

Each CSV row says who paid, how much, and who shared the cost. The tool works
out everyone's net balance and then proposes a small set of transfers that
settles all debts (never more than people-1 transfers).

All money is handled in integer cents, so results never drift by a penny.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Iterable, List, Tuple

EVERYONE = "*"


class ExpenseError(ValueError):
    """Raised for malformed input rows."""


def to_cents(text: str) -> int:
    """Parse a money string like '12.5' or '1,200.00' into integer cents."""
    try:
        value = Decimal(text.replace(",", "").strip())
    except InvalidOperation:
        raise ExpenseError(f"not a valid amount: {text!r}") from None
    if value < 0:
        raise ExpenseError(f"amount must not be negative: {text!r}")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fmt(cents: int, symbol: str = "") -> str:
    """Format integer cents as money, e.g. -1234 -> '-12.34'."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{symbol}{cents // 100}.{cents % 100:02d}"


def parse_participants(field: str, everyone: List[str]) -> Dict[str, int]:
    """Parse 'ana;ben:2' into {'ana': 1, 'ben': 2}. '*' means every known person."""
    field = field.strip()
    if field == EVERYONE or field == "":
        return {name: 1 for name in everyone}
    shares: Dict[str, int] = {}
    for part in field.split(";"):
        part = part.strip()
        if not part:
            continue
        name, _, weight = part.partition(":")
        name = name.strip()
        try:
            w = int(weight) if weight.strip() else 1
        except ValueError:
            raise ExpenseError(f"bad weight in {part!r}") from None
        if w <= 0:
            raise ExpenseError(f"weight must be positive in {part!r}")
        shares[name] = shares.get(name, 0) + w
    if not shares:
        raise ExpenseError("no participants given")
    return shares


def split(cents: int, shares: Dict[str, int]) -> Dict[str, int]:
    """Split cents by weight. Leftover cents go one each, in name order."""
    total_weight = sum(shares.values())
    names = sorted(shares)
    owed = {n: cents * shares[n] // total_weight for n in names}
    leftover = cents - sum(owed.values())
    for n in names[:leftover]:
        owed[n] += 1
    return owed


def read_rows(lines: Iterable[str]) -> List[dict]:
    """Read CSV rows with columns payer, amount, participants[, note]."""
    reader = csv.DictReader(line for line in lines if not line.lstrip().startswith("#"))
    required = {"payer", "amount", "participants"}
    if reader.fieldnames is None or not required <= {f.strip() for f in reader.fieldnames}:
        raise ExpenseError("CSV needs a header with: payer, amount, participants")
    rows = []
    for row in reader:
        rows.append({(k or "").strip(): (v or "").strip() for k, v in row.items()})
    return rows


def compute_balances(rows: List[dict]) -> Dict[str, int]:
    """Net balance per person in cents: positive = is owed money."""
    # Everyone who appears anywhere counts as part of the group for '*'.
    people = set()
    for row in rows:
        people.add(row["payer"])
        if row["participants"] not in ("", EVERYONE):
            people.update(parse_participants(row["participants"], []).keys())
    everyone = sorted(p for p in people if p)

    balances = {p: 0 for p in everyone}
    for i, row in enumerate(rows, start=2):  # line 1 is the header
        try:
            if not row["payer"]:
                raise ExpenseError("missing payer")
            cents = to_cents(row["amount"])
            owed = split(cents, parse_participants(row["participants"], everyone))
        except ExpenseError as exc:
            raise ExpenseError(f"row {i}: {exc}") from None
        balances[row["payer"]] += cents
        for name, share in owed.items():
            balances[name] -= share
    return balances


def settle(balances: Dict[str, int]) -> List[Tuple[str, str, int]]:
    """Greedy settle-up: the biggest debtor pays the biggest creditor, repeatedly.

    Each step zeroes at least one person, so there are at most n-1 transfers.
    Ties break by name so the output is deterministic.
    """
    debtors = sorted(([-b, n] for n, b in balances.items() if b < 0), key=lambda x: (-x[0], x[1]))
    creditors = sorted(([b, n] for n, b in balances.items() if b > 0), key=lambda x: (-x[0], x[1]))
    transfers = []
    while debtors and creditors:
        debt, creditor = debtors[0], creditors[0]
        amount = min(debt[0], creditor[0])
        transfers.append((debt[1], creditor[1], amount))
        debt[0] -= amount
        creditor[0] -= amount
        if debt[0] == 0:
            debtors.pop(0)
        if creditor[0] == 0:
            creditors.pop(0)
        debtors.sort(key=lambda x: (-x[0], x[1]))
        creditors.sort(key=lambda x: (-x[0], x[1]))
    return transfers


def render_text(rows: List[dict], balances: Dict[str, int],
                transfers: List[Tuple[str, str, int]], symbol: str) -> str:
    total = sum(to_cents(r["amount"]) for r in rows)
    width = max([len(n) for n in balances] + [6])
    out = [f"{len(rows)} expenses, total {fmt(total, symbol)}", "", "Balances:"]
    for name in sorted(balances, key=lambda n: (-balances[n], n)):
        b = balances[name]
        tag = "is owed" if b > 0 else "owes" if b < 0 else "settled"
        out.append(f"  {name:<{width}}  {fmt(b, symbol):>12}  {tag}")
    out += ["", "Transfers:" if transfers else "Everyone is already even."]
    for frm, to, amt in transfers:
        out.append(f"  {frm} -> {to}: {fmt(amt, symbol)}")
    return "\n".join(out)


def render_json(balances: Dict[str, int], transfers: List[Tuple[str, str, int]]) -> str:
    return json.dumps({
        "balances": {n: balances[n] / 100 for n in sorted(balances)},
        "transfers": [{"from": f, "to": t, "amount": a / 100} for f, t, a in transfers],
    }, indent=2)


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Settle shared expenses from a CSV file.")
    ap.add_argument("csv", help="CSV file with columns payer, amount, participants (use - for stdin)")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON")
    ap.add_argument("--symbol", default="", help="currency symbol to show, e.g. '$'")
    args = ap.parse_args(argv)

    try:
        if args.csv == "-":
            rows = read_rows(sys.stdin)
        else:
            with open(args.csv, newline="", encoding="utf-8-sig") as fh:
                rows = read_rows(fh)
        balances = compute_balances(rows)
    except (OSError, ExpenseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    transfers = settle(balances)
    print(render_json(balances, transfers) if args.json
          else render_text(rows, balances, transfers, args.symbol))
    return 0


if __name__ == "__main__":
    sys.exit(main())
