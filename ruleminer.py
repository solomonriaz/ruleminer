"""Finds the rules that a table follows although some cells are wrong, and then finds these cells.

"The postcode decides the city" is such a rule. Nobody wrote it down, and with a few typing mistakes in
the table it is no longer true for all rows. Here, a rule counts if it explains a column much better
than chance would. Then the rows that break it are looked at, to find out which cell is wrong and what
should be there.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Hashable, Mapping, Sequence
from difflib import SequenceMatcher
from itertools import combinations
from typing import NamedTuple

import numpy as np


class Rule(NamedTuple):
    columns: tuple[str, ...]
    decides: str
    score: float  # 1 if there are no exceptions, about 0 if it is not better than chance
    exceptions: int

    def __str__(self) -> str:
        return f"{' and '.join(self.columns)} -> {self.decides}"


class Suspect(NamedTuple):
    row: int
    column: str
    value: Hashable
    better: Hashable
    rules: int  # so many broken rules would be fine with the better value


def _codes(values: Sequence[Hashable]) -> np.ndarray:
    """Numbers instead of values, 0 for the first one that appears."""
    known: dict[Hashable, int] = {}
    return np.array([known.setdefault(value, len(known)) for value in values], dtype=np.int64)


def _join(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.unique(a * (int(b.max(initial=0)) + 1) + b, return_inverse=True)[1]


def strength(x: np.ndarray, y: np.ndarray) -> tuple[float, int, float]:
    """How well x decides y, and the number of exceptions. Take two rows with the same x at random. How
    likely do they have the same y? This is compared with what would happen if y were shuffled. Then
    a column with nearly unique values gets no credit for deciding everything. The third number says
    how much there was to see: the surprises that are to be expected if x and y have no connection."""
    rows = len(x)
    groups = np.bincount(x)
    both, counts = np.unique(x * (int(y.max()) + 1) + y, return_counts=True)
    owner = both // (int(y.max()) + 1)
    inside = float((counts.astype(float) ** 2 / groups[owner]).sum() / rows)
    before = float((np.bincount(y).astype(float) ** 2).sum() / rows**2)
    most = np.zeros(len(groups), dtype=np.int64)
    np.maximum.at(most, owner, counts)
    exceptions = rows - int(most.sum())
    kinds = int((groups > 0).sum())
    if before == 1 or kinds == rows:
        return 0.0, exceptions, 0.0  # nothing to decide, or nothing to compare
    score = 1 - (1 - inside) / (1 - before) * (rows - 1) / (rows - kinds)
    return score, exceptions, (rows - kinds) * (1 - before)


def mine(table: Mapping[str, Sequence[Hashable]], most: int = 2, limit: float = 0.8) -> list[Rule]:
    """All rules with up to `most` columns on the left and a score of at least `limit`. If fewer
    columns are enough, the longer rules are left out."""
    codes = {name: _codes(values) for name, values in table.items()}
    if len({len(c) for c in codes.values()}) > 1:
        raise ValueError("all columns must have the same length")
    if not codes or len(next(iter(codes.values()))) < 2:
        return []
    found: list[Rule] = []
    joined: dict[tuple[str, ...], np.ndarray] = {}
    for size in range(1, most + 1):
        for columns in combinations(codes, size):
            joined[columns] = codes[columns[0]] if size == 1 else _join(joined[columns[:-1]], codes[columns[-1]])  # fmt: skip
            for name, code in codes.items():
                if name in columns or any(r.decides == name and set(r.columns) <= set(columns) for r in found):  # fmt: skip
                    continue
                score, exceptions, surprises = strength(joined[columns], code)
                if score >= limit and surprises >= 10:  # less could be an accident
                    found.append(Rule(columns, name, score, exceptions))
    return sorted(found, key=lambda rule: (len(rule.columns), -rule.score))


class _Votes:
    """What the other rows say for each combination on the left side of a rule."""

    def __init__(self, table: Mapping[str, Sequence[Hashable]], rule: Rule) -> None:
        self.rule = rule
        self.left = [table[name] for name in rule.columns]
        self.right = table[rule.decides]
        self.groups: dict[tuple, Counter] = defaultdict(Counter)
        for row in range(len(self.right)):
            self.groups[tuple(c[row] for c in self.left)][self.right[row]] += 1
        # For every column on the left: which values lead to this result, if the others stay?
        self.back: list[dict[tuple, list]] = [defaultdict(list) for _ in rule.columns]
        for key, votes in self.groups.items():
            if (value := self.winner(votes)) is not None:
                for i, back in enumerate(self.back):
                    back[(*key[:i], *key[i + 1 :], value)].append(key[i])

    @staticmethod
    def winner(votes: Counter) -> Hashable:
        """The value of the clear majority, if there are at least two votes for it."""
        ((value, count),) = votes.most_common(1)
        return value if count >= 2 and count > 0.6 * votes.total() else None

    def expected(self, row: int, key: tuple) -> Hashable:
        """What the others say. The row itself has no vote."""
        votes = self.groups.get(key)
        if not votes:
            return None
        if key == tuple(c[row] for c in self.left):
            votes = votes - Counter([self.right[row]])
        return self.winner(votes) if votes else None


def suspects(table: Mapping[str, Sequence[Hashable]], rules: Sequence[Rule]) -> list[Suspect]:
    """Looks at every row that breaks rules, and searches for the one cell that explains it best."""
    votes = [_Votes(table, rule) for rule in rules]
    counts = {name: Counter(values) for name, values in table.items()}
    rows = len(next(iter(table.values()), ()))
    found = []
    for row in range(rows):
        cells = {name: values[row] for name, values in table.items()}

        def broken(cells: dict, row: int = row) -> set[int]:
            result = set()
            for i, v in enumerate(votes):
                want = v.expected(row, tuple(cells[name] for name in v.rule.columns))
                if want is not None and want != cells[v.rule.decides]:
                    result.add(i)
            return result

        before = broken(cells)
        ideas: dict[tuple[str, Hashable], None] = {}
        for i in sorted(before):
            v, key = votes[i], tuple(cells[name] for name in votes[i].rule.columns)
            ideas[v.rule.decides, v.expected(row, key)] = None
            for at, name in enumerate(v.rule.columns):
                others = v.back[at].get((*key[:at], *key[at + 1 :], cells[v.rule.decides]), [])
                ideas.update(dict.fromkeys((name, value) for value in others[:50]))
        best = []
        for name, value in ideas:
            after = broken({**cells, name: value})
            # A value that nobody else has is suspicious, above all if it looks like a known one.
            alone = counts[name][cells[name]] == 1
            alike = 1 + SequenceMatcher(None, str(cells[name]), str(value)).ratio() if alone else 0
            best.append((len(before) - len(after), alike, name, value))
        best = [idea for idea in best if idea[0] > 0]
        if not best:
            continue
        best.sort(key=lambda idea: (-idea[0], -idea[1]))
        if len(best) > 1 and best[0][:2] == best[1][:2] and best[0][2] != best[1][2]:
            continue  # Two cells explain it equally well.
        fixed, _, name, value = best[0]
        found.append(Suspect(row, name, cells[name], value, fixed))
    return found
