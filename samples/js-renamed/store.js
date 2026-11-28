/* The JavaScript sample with names changed, comments and formatting altered. */
function stockWorth(products) {
  let worth = 0;
  for (const p of Object.values(products)) {
    if (p.count > 0) worth += p.count * p.cost;
  }
  return Math.round(worth * 100) / 100;
}

const nearlyEmpty = (products, minimum = 5) => {
  const found = [];
  for (const [code, p] of Object.entries(products)) {
    if (p.count < minimum) { found.push([code, p.count]); }
  }
  return found.sort((x, y) => x[1] - y[1]);
};

class Till {
  sell(products, code, amount) {
    const p = products[code];
    if (!p) throw new Error(`No such product: ${code}`);
    if (p.count < amount) throw new Error("Out of stock");
    p.count -= amount;
    return p.count * p.cost;
  }
}

module.exports = { stockWorth, nearlyEmpty, Till };
