"""Makes up a table of orders that follows known rules, and then spoils some cells."""

import random
from itertools import combinations

RULES = [
    ({"customer"}, "postcode"), ({"postcode"}, "city"), ({"city"}, "country"), ({"country"}, "currency"),
    ({"product"}, "category"), ({"product", "country"}, "price"), ({"category", "country"}, "tax"),
]  # fmt: skip
CITIES = {
    "Austria": ["Wien", "Graz", "Linz", "Salzburg"], "Germany": ["Berlin", "Hamburg", "Bremen", "Dresden", "Kassel"],
    "France": ["Paris", "Lyon", "Nantes", "Lille"], "Poland": ["Krakow", "Gdansk", "Lodz"], "Norway": ["Oslo", "Bergen", "Tromso"],
}  # fmt: skip
CURRENCY = {"Austria": "EUR", "Germany": "EUR", "France": "EUR", "Poland": "PLN", "Norway": "NOK"}
CATEGORIES = ["books", "tools", "garden", "kitchen", "toys", "sports"]


def clean(seed, rows=5000):
    rng = random.Random(seed)
    towns = [(country, city) for country, cities in CITIES.items() for city in cities]
    codes = rng.sample(range(10_000, 99_999), 120)
    postcodes = [(str(code), *rng.choice(towns)) for code in codes]
    customers = [(f"C{i:04}", *rng.choice(postcodes)) for i in range(600)]
    products = [(f"P{i:03}", rng.choice(CATEGORIES)) for i in range(150)]
    prices = {(p, c): round(rng.uniform(2, 400), 2) for p, _ in products for c in CITIES}
    taxes = {(k, c): rng.choice([5, 7, 10, 19, 20, 23, 25]) for k in CATEGORIES for c in CITIES}
    names = ["order", "customer", "postcode", "city", "country", "currency", "product", "category", "price", "tax", "quantity", "status", "week"]  # fmt: skip
    table = {name: [] for name in names}
    for i in range(rows):
        customer, postcode, country, city = rng.choice(customers)
        product, category = rng.choice(products)
        status = "sent" if rng.random() < 0.97 else rng.choice(["lost", "returned"])
        values = [f"N{i}", customer, postcode, city, country, CURRENCY[country], product, category, prices[product, country], taxes[category, country], rng.randint(1, 5), status, rng.randint(1, 52)]  # fmt: skip
        for name, value in zip(names, values):
            table[name].append(value)
    return table


def typo(rng, value):
    text = str(value)
    i = rng.randrange(len(text))
    letter = rng.choice("0123456789" if text[i].isdigit() else "abcdefghiklmnoprstuvwz")
    new = rng.choice([text[:i] + text[i + 1 :], text[:i] + letter + text[i:], text[:i] + letter + text[i + 1 :]])  # fmt: skip
    if isinstance(value, str):
        return new
    try:
        return type(value)(new)
    except ValueError:
        return value


def spoil(table, seed, share=0.01):
    """Changes this share of all cells. Half of them get a typing mistake, half get a value from
    another row. Returns the new table and {(row, column): the right value}."""
    rng = random.Random(seed)
    dirty = {name: list(values) for name, values in table.items()}
    wrong = {}
    for name, values in table.items():
        for row, value in enumerate(values):
            if rng.random() < share:
                new = typo(rng, value) if rng.random() < 0.5 else rng.choice(values)
                if new != value:
                    dirty[name][row] = new
                    wrong[row, name] = value
    return dirty, wrong


def follows(known):
    """Everything that these columns decide, directly or through other columns."""
    known = set(known)
    while more := {y for x, y in RULES if x <= known} - known:
        known |= more
    return known


def true_rules(columns, most=2):
    """All rules that must hold because of RULES, without columns that are not needed."""
    found = set()
    columns = [c for c in columns if c != "order"]  # it is unique, so there is nothing to see
    for size in range(1, most + 1):
        for left in combinations(columns, size):
            for name in follows(left) - set(left):
                if not any(name in follows(set(left) - {c}) for c in left):
                    found.add((frozenset(left), name))
    return found
