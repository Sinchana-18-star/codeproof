import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** The Java version of the inventory sample. */
public class Inventory {
    private final Map<String, Item> items;

    public Inventory(Map<String, Item> items) {
        this.items = items;
    }

    public double totalValue() {
        double total = 0;
        for (Item item : items.values()) {
            if (item.quantity > 0) {
                total += item.quantity * item.price;
            }
        }
        return Math.round(total * 100) / 100.0;
    }

    public List<String> lowStock(int threshold) {
        List<String> result = new ArrayList<>();
        for (Map.Entry<String, Item> entry : items.entrySet()) {
            if (entry.getValue().quantity < threshold) {
                result.add(entry.getKey());
            }
        }
        result.sort(null);
        return result;
    }

    public double applySale(String sku, int quantity) {
        Item item = items.get(sku);
        if (item == null) {
            throw new IllegalArgumentException("Unknown item: " + sku);
        }
        if (item.quantity < quantity) {
            throw new IllegalStateException("Not enough stock");
        }
        item.quantity -= quantity;
        return item.quantity * item.price;
    }
}
