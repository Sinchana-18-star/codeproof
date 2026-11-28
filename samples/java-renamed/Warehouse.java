import java.util.ArrayList;
import java.util.List;
import java.util.Map;

// The Java inventory sample with every name changed and comments removed.
public class Warehouse {
    private final Map<String, Product> stock;

    public Warehouse(Map<String, Product> stock) {
        this.stock = stock;
    }

    public double stockWorth() {
        double worth = 0;
        for (Product p : stock.values()) {
            if (p.count > 0) { worth += p.count * p.cost; }
        }
        return Math.round(worth * 100) / 100.0;
    }

    public List<String> nearlyEmpty(int minimum) {
        List<String> found = new ArrayList<>();
        for (Map.Entry<String, Product> e : stock.entrySet()) {
            if (e.getValue().count < minimum) {
                found.add(e.getKey());
            }
        }
        found.sort(null);
        return found;
    }

    public double sell(String code, int amount) {
        Product p = stock.get(code);
        if (p == null) {
            throw new IllegalArgumentException("No such product: " + code);
        }
        if (p.count < amount) {
            throw new IllegalStateException("Out of stock");
        }
        p.count -= amount;
        return p.count * p.cost;
    }
}
