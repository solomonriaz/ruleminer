"""Tables of orders with known rules and more and more wrong cells: which rules are found, and which
wrong cells? Writes results.json."""

import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

import numpy as np

from orders import clean, spoil, true_rules
from ruleminer import _codes, _join, mine, strength, suspects


def by_exceptions(table, allowed, most=2):
    """The usual measure: a rule may have this share of exceptions."""
    codes, found = {name: _codes(values) for name, values in table.items()}, set()
    rows = len(next(iter(table.values())))
    for size in range(1, most + 1):
        for left in combinations(codes, size):
            x = codes[left[0]] if size == 1 else _join(codes[left[0]], codes[left[1]])
            for name, y in codes.items():
                if name in left or any(d == name and c <= set(left) for c, d in found):
                    continue
                if strength(x, y)[1] <= allowed * rows:
                    found.add((frozenset(left), name))
    return found


def rates(found, truth):
    return [len(found & truth), len(found), len(truth)]


def percent(counts):
    right, found, truth = np.sum(counts, axis=0)
    return {"precision": round(100 * float(right) / max(found, 1), 1), "recall": round(100 * float(right) / max(truth, 1), 1)}  # fmt: skip


def one(job):
    share, seed = job
    table = clean(seed)
    dirty, wrong = spoil(table, seed, share)
    truth = true_rules(table)
    begin = time.perf_counter()
    mined = mine(dirty)
    found = suspects(dirty, mined)
    seconds = time.perf_counter() - begin
    rules = {"ruleminer": rates({(frozenset(r.columns), r.decides) for r in mined}, truth)}
    for allowed in (0.0, 0.01, 0.05, 0.1):
        rules[f"{allowed:.0%} exceptions"] = rates(by_exceptions(dirty, allowed), truth)
    covered = {c for left, right in truth for c in (*left, right)}
    hidden = {cell for cell in wrong if cell[1] in covered}
    hits = [s for s in found if (s.row, s.column) in wrong]
    repaired = sum(wrong[s.row, s.column] == s.better for s in hits)
    others = [str(r) for r in mined if (frozenset(r.columns), r.decides) not in truth]
    return rules, rates({(s.row, s.column) for s in found}, hidden), (repaired, len(hits)), seconds, len(truth), others  # fmt: skip


if __name__ == "__main__":
    results = {"rows": 5000, "columns": len(clean(0, 10)), "rules": {}, "cells": {}, "others": {}}
    with ProcessPoolExecutor() as pool:
        for share in (0.0, 0.01, 0.03, 0.05, 0.1):
            runs = list(pool.map(one, [(share, seed) for seed in range(600, 610)]))
            name = f"{share:.0%}"
            results["rules"][name] = {way: percent([r[0][way] for r in runs]) for way in runs[0][0]}
            results["others"][name] = Counter(rule for r in runs for rule in r[5]).most_common(8)
            if share:
                right, hits = np.sum([r[2] for r in runs], axis=0)
                results["cells"][name] = {**percent([r[1] for r in runs]), "right value": round(100 * right / max(hits, 1), 1)}  # fmt: skip
            print(share, results["rules"][name], results["cells"].get(name))
    results["seconds"] = {
        f"{share:.0%}": round(one((share, 600))[3], 1) for share in (0.0, 0.01, 0.05)
    }
    results["true rules"] = sorted({r[4] for r in runs})
    print(results["others"], results["true rules"])
    with open("results.json", "w") as file:
        json.dump(results, file, indent=2)
