import random
from collections import Counter
from itertools import combinations

import numpy as np
import pytest

from orders import clean, follows, spoil, true_rules
from ruleminer import Rule, _codes, mine, strength, suspects


def slow_strength(x, y):
    """The same number, straight from its definition: with sums over all pairs of rows."""
    n = len(x)

    def same(y):
        groups = Counter(x)
        return (
            sum(Counter(b for a, b in zip(x, y) if a == g)[v] / groups[g] for g, v in zip(x, y)) / n
        )

    shuffled = sum(Counter(y)[v] / n for v in y) / n
    kinds = len(set(x))
    if shuffled == 1 or kinds == n:
        return 0.0
    chance = shuffled + (kinds - 1) / (n - 1) * (1 - shuffled)
    return (same(y) - chance) / (1 - chance)


def test_the_score_is_what_it_says():
    rng = random.Random(0)
    for _ in range(300):
        n = rng.randint(2, 25)
        x, y = ([rng.randrange(rng.randint(1, 8)) for _ in range(n)] for _ in range(2))
        score, exceptions, _ = strength(_codes(x), _codes(y))
        assert score == pytest.approx(slow_strength(x, y), abs=1e-9)
        most = {g: Counter(b for a, b in zip(x, y) if a == g).most_common(1)[0][1] for g in x}
        assert exceptions == n - sum(most.values())


def test_chance_gets_nothing():
    """The average over many shuffled columns is 0, no matter how many different values there are."""
    rng = np.random.default_rng(0)
    y = _codes(rng.integers(0, 4, 200).tolist())
    for kinds in (2, 20, 150):
        x = rng.integers(0, kinds, 200)
        scores = [strength(x, rng.permutation(y))[0] for _ in range(400)]
        assert abs(np.mean(scores)) < 4 * np.std(scores) / 20


def test_mining_a_clean_table():
    """Finds all rules that were built in. There may be others that are true by accident."""
    table = clean(1, rows=3000)
    found = {(frozenset(r.columns), r.decides) for r in mine(table) if r.score > 0.9999}
    assert true_rules(table) <= found
    for rule in mine(table):
        if rule.score == 1:
            seen = {}
            for key, value in zip(zip(*(table[c] for c in rule.columns)), table[rule.decides]):
                assert seen.setdefault(key, value) == value


def test_mining_against_a_plain_search():
    for seed in range(40):
        rng = random.Random(seed)
        table = {
            name: [rng.randrange(k) for _ in range(30)] for name, k in zip("abcd", (2, 3, 4, 6))
        }
        table["e"] = [
            (a + b) % 3 if rng.random() < 0.95 else 9 for a, b in zip(table["a"], table["b"])
        ]
        expected = set()
        for size in (1, 2, 3):
            for left in combinations("abcde", size):
                for name in set("abcde") - set(left):
                    if any(set(x) < set(left) and y == name for x, y in expected):
                        continue
                    x, y = list(zip(*(table[c] for c in left))), table[name]
                    surprises = (30 - len(set(x))) * (
                        1 - sum((n / 30) ** 2 for n in Counter(y).values())
                    )
                    if slow_strength(x, y) >= 0.8 and surprises >= 10:
                        expected.add((left, name))
        assert {(r.columns, r.decides) for r in mine(table, most=3)} == expected


def test_finding_the_wrong_cell():
    table = {
        "postcode": ["1010"] * 5 + ["8010"] * 5,
        "city": ["Wien"] * 5 + ["Graz"] * 5,
        "country": ["Austria"] * 10,
    }
    rules = [Rule(("postcode",), "city", 1.0, 0), Rule(("city",), "postcode", 1.0, 0)]
    table["city"][2] = "Wein"
    (suspect,) = suspects(table, rules)
    assert suspect[:4] == (2, "city", "Wein", "Wien")
    table["city"][2] = "Graz"
    assert suspects(table, rules) == [], "the postcode or the city could be wrong"
    table["area"] = ["1"] * 5 + ["8"] * 5
    more = [*rules, Rule(("postcode",), "area", 1.0, 0), Rule(("area",), "postcode", 1.0, 0)]
    (suspect,) = suspects(table, more)
    assert suspect[:4] == (2, "city", "Graz", "Wien"), "two against one"


def test_a_spoiled_table():
    table = clean(2, rows=3000)
    dirty, wrong = spoil(table, 2)
    rules = mine(dirty)
    truth = true_rules(table)
    found = {(frozenset(r.columns), r.decides) for r in rules}
    assert len(found & truth) >= 0.9 * len(truth)
    suspicious = suspects(dirty, rules)
    right = [s for s in suspicious if (s.row, s.column) in wrong]
    assert len(right) > 0.8 * len(suspicious)


def test_the_list_of_true_rules():
    assert follows({"customer"}) == {"customer", "postcode", "city", "country", "currency"}
    truth = true_rules(
        [
            "customer",
            "postcode",
            "city",
            "country",
            "currency",
            "product",
            "category",
            "price",
            "tax",
        ]
    )
    assert (frozenset({"city", "product"}), "price") in truth
    assert (frozenset({"customer", "product"}), "city") not in truth, "the customer is enough"


def test_an_accident_is_no_rule():
    """Nearly all numbers are unique. The three pairs of rows that share one agree by chance."""
    table = {"number": [*range(97), 0, 1, 2], "state": ["on"] * 90 + ["off"] * 7 + ["on"] * 3}
    assert strength(_codes(table["number"]), _codes(table["state"]))[0] == 1
    assert mine(table) == []


def test_small_and_odd_tables():
    assert mine({}) == [] == mine({"a": [1]})
    assert mine({"a": [1, 1, 1], "b": [1, 2, 3]}) == [], "a constant is no rule"
    with pytest.raises(ValueError, match="same length"):
        mine({"a": [1, 2], "b": [1]})
