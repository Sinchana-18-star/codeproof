"""A small inventory tracker, used as the 'original' sample project."""
import json


def load_inventory(path):
    """Read stock items from a JSON file."""
    with open(path, encoding="utf-8") as handle:
        items = json.load(handle)
    return {item["sku"]: item for item in items if item.get("active", True)}


def total_value(inventory):
    total = 0
    for item in inventory.values():
        if item["quantity"] > 0:
            total += item["quantity"] * item["price"]
    return round(total, 2)


def low_stock(inventory, threshold=5):
    result = []
    for sku, item in inventory.items():
        if item["quantity"] < threshold:
            result.append((sku, item["quantity"]))
    result.sort(key=lambda pair: pair[1])
    return result


def apply_sale(inventory, sku, quantity):
    if sku not in inventory:
        raise KeyError(f"Unknown item: {sku}")
    item = inventory[sku]
    if item["quantity"] < quantity:
        raise ValueError("Not enough stock")
    item["quantity"] -= quantity
    return item["quantity"] * item["price"]


def restock_plan(inventory, target=20):
    plan = {}
    for sku, item in inventory.items():
        missing = target - item["quantity"]
        if missing > 0 and item.get("active", True):
            plan[sku] = {"order": missing, "cost": missing * item["price"] * 0.8}
    return plan
