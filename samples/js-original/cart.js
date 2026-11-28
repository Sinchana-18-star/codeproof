// The JavaScript version of the inventory sample.
function totalValue(inventory) {
  let total = 0;
  for (const item of Object.values(inventory)) {
    if (item.quantity > 0) {
      total += item.quantity * item.price;
    }
  }
  return Math.round(total * 100) / 100;
}

const lowStock = (inventory, threshold = 5) => {
  const result = [];
  for (const [sku, item] of Object.entries(inventory)) {
    if (item.quantity < threshold) {
      result.push([sku, item.quantity]);
    }
  }
  return result.sort((a, b) => a[1] - b[1]);
};

class Register {
  applySale(inventory, sku, quantity) {
    const item = inventory[sku];
    if (!item) {
      throw new Error(`Unknown item: ${sku}`);
    }
    if (item.quantity < quantity) {
      throw new Error("Not enough stock");
    }
    item.quantity -= quantity;
    return item.quantity * item.price;
  }
}

module.exports = { totalValue, lowStock, Register };
