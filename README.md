# ruleminer

[![tests](https://github.com/solomonriaz/ruleminer/actions/workflows/tests.yml/badge.svg)](https://github.com/solomonriaz/ruleminer/actions/workflows/tests.yml)

"The postcode decides the city" is a rule that many tables follow, although nobody wrote it down. With a few typing mistakes in the table it is no longer true for all rows, and a plain search does not find it. `ruleminer` finds such rules in spite of mistakes, and then uses them to find the mistakes. In tables of orders where one cell in a hundred is wrong, it finds all 23 rules that were built in and 89% of the wrong cells they can reveal. 94% of the cells it points at are wrong.

```python
from orders import clean, spoil
from ruleminer import mine, suspects

table, wrong = spoil(clean(seed=1), seed=1, share=0.01)
rules = mine(table)
print(len(rules), "rules, such as", rules[0], "and", rules[-1])
for suspect in suspects(table, rules)[:4]:
    print(f"row {suspect.row}, {suspect.column}: {suspect.value!r} should be {suspect.better!r}")
```

```
28 rules, such as postcode -> city and customer and product -> tax
row 16, country: 'Germbany' should be 'Germany'
row 25, customer: 'C0143' should be 'C0038'
row 49, postcode: '67394' should be '98715'
row 53, price: 398.32 should be 241.25
```

## Inspired by Palantir

In Foundry you can write down [expectations](https://www.palantir.com/docs/foundry/maintaining-pipelines/define-data-expectations/) about a dataset as code, and a failed check can stop a build. I asked myself where such expectations come from. Many of them are already in the data.

This is an independent project. It is not affiliated with Palantir.

## How it works

**Finding rules.** All single columns and all pairs of columns are tried on the left side. If a column alone is enough, longer rules with it are left out. That is the search of [TANE](https://doi.org/10.1093/comjnl/42.2.100).

The important part is the score. Counting exceptions is not enough. A column in which 97% of the cells say "sent" is "decided" by everything with 3% exceptions, and a column with unique numbers "decides" everything. So the score takes two rows with the same left side at random, asks how often the right side is the same, and compares this with what a shuffled column would give. It is 1 without exceptions and 0 on average for columns without any connection. [Parciak and others](https://doi.org/10.1109/ICDE60146.2024.00270) compare many such measures. This one is called μ there. If fewer than ten exceptions were to be expected by chance, the rule is not reported at all.

**Finding cells.** For every row that breaks rules, single changes are tried: a new value on the right side, or another one on the left side that would make the row fit. The change that repairs the most rules wins. If two cells explain a row equally well, the one with a value that appears nowhere else is blamed. If that does not help either, nothing is reported.

## Results

From `results.json`, written by `python benchmark.py`. Ten tables with 5,000 orders and 13 columns that I did not look at before. Half of the wrong cells are typing mistakes, half are values from another row. The numbers are the share of the built-in rules that were found, and the share of found rules that were built in.

| Wrong cells | `ruleminer` | Up to 1% exceptions | Up to 5% exceptions | Up to 10% exceptions |
| --- | --- | --- | --- | --- |
| 0% | 100% / 80% | 100% / 47% | 100% / 40% | 100% / 33% |
| 1% | 100% / 81% | 30% / 9% | 100% / 40% | 100% / 33% |
| 3% | 100% / 82% | 9% / 2% | 94% / 34% | 100% / 33% |
| 5% | 89% / 64% | 9% / 2% | 32% / 7% | 100% / 33% |
| 10% | 0% / 0% | 9% / 2% | 17% / 3% | 36% / 7% |

Most of the other rules that `ruleminer` reports say that the price decides the product, the country and so on. I did not build them in, but they are nearly true. Prices like 283.17 rarely appear for two products.

| Wrong cells | Found | Right to suspect | Right value proposed |
| --- | --- | --- | --- |
| 1% | 89.0% | 94.3% | 93.8% |
| 3% | 82.5% | 98.3% | 93.6% |
| 5% | 76.9% | 98.9% | 93.1% |
| 10% | 24.9% | 99.5% | 99.2% |

"Found" only counts cells in columns that are part of a built-in rule. A wrong quantity cannot be found, because no rule says anything about it.

## Where it fails

With ten wrong cells in a hundred, none of the built-in rules is found. The score looks at two rows with two cells each, and all four are only right in 66% of the cases. That is less than the limit of 0.8. A lower limit helps, but it also lets in rules that are not true.

Finding cells is slow in tables with many mistakes, because every possible change is checked against all rules. These tables take 1.4 seconds with 1% wrong cells and 5.2 seconds with 5%.

## Run it

```
git clone https://github.com/solomonriaz/ruleminer
cd ruleminer
pip install -e ".[dev]"
pytest
python benchmark.py
```

## Limitations

- Only rules of the kind "these columns decide that one". It does not find ranges or sums.
- Rules with three columns on the left are possible with `most=3`. That takes longer, and accidents get more likely.
- It proposes. A rule can be true for all rows and still be an accident.

## License

MIT, for the code in this repository.
