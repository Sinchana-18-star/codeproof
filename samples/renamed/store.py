# The 'original' sample with every name changed and comments and formatting altered.
import json


def read_products(filename):
    with open(filename, encoding="utf-8") as fp:
        rows = json.load(fp)
    return {row["id"]: row for row in rows if row.get("enabled", True)}


def stock_worth(products):
    worth = 0
    for product in products.values():
        if product["count"] > 0:
            worth += product["count"] * product["cost"]  # value of this line
    return round(worth, 2)


def nearly_empty(products, minimum=5):
    found = []
    for code, product in products.items():
        if product["count"] < minimum:
            found.append((code, product["count"]))
    found.sort(key=lambda entry: entry[1])
    return found


def sell(products, code, amount):
    if code not in products:
        raise KeyError(f"No such product: {code}")
    product = products[code]
    if product["count"] < amount:
        raise ValueError("Out of stock")
    product["count"] -= amount
    return product["count"] * product["cost"]


def reorder(products, goal=20):
    orders = {}
    for code, product in products.items():
        needed = goal - product["count"]
        if needed > 0 and product.get("enabled", True):
            orders[code] = {"buy": needed, "price": needed * product["cost"] * 0.8}
    return orders
