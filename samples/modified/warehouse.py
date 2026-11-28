# The 'original' sample, renamed and partly rewritten: some lines added or changed.
import json
import logging

log = logging.getLogger(__name__)


def read_products(filename):
    log.info("Loading %s", filename)
    with open(filename, encoding="utf-8") as fp:
        rows = json.load(fp)
    return {row["id"]: row for row in rows if row.get("enabled", True)}


def stock_worth(products, tax=0.0):
    worth = 0
    for product in products.values():
        if product["count"] > 0:
            worth += product["count"] * product["cost"]
    log.debug("Worth before tax: %s", worth)
    return round(worth * (1 + tax), 2)


def nearly_empty(products, minimum=5):
    found = []
    for code, product in products.items():
        if product["count"] < minimum:
            found.append((code, product["count"]))
    found.sort(key=lambda entry: entry[1], reverse=True)
    if not found:
        log.info("Nothing is low on stock")
    return found


def sell(products, code, amount):
    if code not in products:
        raise KeyError(f"No such product: {code}")
    if amount <= 0:
        raise ValueError("Amount must be positive")
    product = products[code]
    if product["count"] < amount:
        raise ValueError("Out of stock")
    product["count"] -= amount
    log.info("Sold %s of %s", amount, code)
    return product["count"] * product["cost"]


def reorder(products, goal=20):
    orders = {}
    for code, product in products.items():
        needed = goal - product["count"]
        if needed > 0 and product.get("enabled", True):
            orders[code] = {"buy": needed, "price": needed * product["cost"] * 0.8}
    log.info("Prepared %s orders", len(orders))
    return orders
