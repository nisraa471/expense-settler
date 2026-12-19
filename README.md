# expense-settler

A tiny Python CLI that turns a CSV of shared expenses (a trip, a flat, a team
lunch) into a **short list of payments** that settles everyone up.

- Splits each expense evenly or by weights (`ben:2` pays a double share)
- `*` means "split between everyone in the group"
- Works in integer cents, so balances always add up to exactly zero
- Greedy settle-up: never more than *people − 1* transfers
- Text or JSON output, no dependencies (Python 3.8+)

## Install / run

```bash
git clone https://github.com/nisraa471/expense-settler
cd expense-settler
python settle.py examples/trip.csv --symbol '$'
```

Read from stdin with `-`, and get JSON with `--json`:

```bash
cat expenses.csv | python settle.py - --json
```

## CSV format

| column         | meaning                                                        |
|----------------|----------------------------------------------------------------|
| `payer`        | who paid                                                       |
| `amount`       | how much (e.g. `12.50`, `1,200`)                               |
| `participants` | `;`-separated names, optional `:weight`, or `*` for everyone   |
| `note`         | optional, ignored                                              |

Lines starting with `#` are comments.

```csv
payer,amount,participants,note
ana,120.00,*,cabin deposit
ben,45.30,*,groceries
cara,60,ana;cara,museum tickets
dev,33.33,ben;cara;dev,taxi
ana,90,ben:2;dev,fuel
```

## Example output

```
5 expenses, total $348.63

Balances:
  ana          $138.67  is owed
  cara         -$22.43  owes
  dev          -$49.10  owes
  ben          -$67.14  owes

Transfers:
  ben -> ana: $67.14
  dev -> ana: $49.10
  cara -> ana: $22.43
```

When a split doesn't divide evenly, the leftover cents go one each to
participants in alphabetical order, so results are deterministic.

## Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT
