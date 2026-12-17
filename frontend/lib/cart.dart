import 'package:flutter/foundation.dart';

String rupees(num n) {
  final whole = n == n.roundToDouble();
  return '₹${n.toStringAsFixed(whole ? 0 : 2)}';
}

class CartLine {
  final int productId;
  final String name;
  final double price;
  final int maxQty;
  int qty;
  CartLine(this.productId, this.name, this.price, this.maxQty, this.qty);
}

/// Customer ka cart. App band hone tak ek hi jagah rehta hai.
class Cart extends ChangeNotifier {
  static final Cart instance = Cart();
  final Map<int, CartLine> lines = {};

  int get count => lines.values.fold(0, (a, l) => a + l.qty);
  double get total => lines.values.fold(0.0, (a, l) => a + l.qty * l.price);

  void add(Map<String, dynamic> p) {
    final id = p['id'] as int;
    final stock = p['stock_qty'] as int;
    final line = lines[id];
    if (line == null) {
      lines[id] = CartLine(id, p['name'] as String, ((p['sale_price'] ?? p['price']) as num).toDouble(), stock, 1);
    } else if (line.qty < line.maxQty) {
      line.qty++;
    }
    notifyListeners();
  }

  void setQty(int id, int qty) {
    final line = lines[id];
    if (line == null) return;
    if (qty <= 0) {
      lines.remove(id);
    } else {
      line.qty = qty > line.maxQty ? line.maxQty : qty;
    }
    notifyListeners();
  }

  void clear() {
    lines.clear();
    notifyListeners();
  }
}

String _pctText(num pct) => pct == pct.roundToDouble() ? pct.toStringAsFixed(0) : pct.toStringAsFixed(1);

/// Request ki ek item ki line. Discount laga ho to MRP aur % bhi dikhata hai.
String itemLine(Map<String, dynamic> i) {
  final pct = ((i['discount_percent'] as num?) ?? 0).toDouble();
  final base = '${i['product_name']} × ${i['qty']} @ ${rupees(i['price_at_request'] as num)}';
  if (pct <= 0) return base;
  return '$base  (MRP ${rupees(i['mrp'] as num)}, -${_pctText(pct)}% ${i['discount_label']})';
}

String percentText(num pct) => _pctText(pct);