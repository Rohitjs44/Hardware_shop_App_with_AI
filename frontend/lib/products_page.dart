import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'cart.dart';

class ProductsPage extends StatefulWidget {
  final VoidCallback onSent;
  const ProductsPage({super.key, required this.onSent});

  @override
  State<ProductsPage> createState() => _ProductsPageState();
}

class _ProductsPageState extends State<ProductsPage> {
  final _q = TextEditingController();
  Timer? _debounce;
  List<dynamic> _cats = [];
  List<dynamic> _offers = [];
  List<dynamic> _items = [];
  int? _cat;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _init();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _q.dispose();
    super.dispose();
  }

  Future<void> _init() async {
    try {
      _cats = (await Api.get('/categories')) as List;
    } on ApiException catch (_) {}
    try {
      _offers = (await Api.get('/discounts/public')) as List;
    } on ApiException catch (_) {}
    await _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final catPart = _cat != null ? '&category_id=$_cat' : '';
      final path = '/products?limit=100&query=${Uri.encodeQueryComponent(_q.text.trim())}$catPart';
      final data = (await Api.get(path)) as List;
      if (!mounted) return;
      setState(() {
        _items = data;
        _loading = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.message;
        _loading = false;
      });
    }
  }

  void _openCart() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => CartSheet(onSent: widget.onSent),
    );
  }

  Widget _chip(String label, bool selected, VoidCallback onTap) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 4),
      child: ChoiceChip(label: Text(label), selected: selected, onSelected: (_) => onTap()),
    );
  }

  Widget _card(Map<String, dynamic> p) {
    final stock = p['stock_qty'] as int;
    final detail = '${p['brand'] ?? ''} ${p['size'] ?? ''}'.trim();
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(p['name'] as String, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 16)),
                  if (detail.isNotEmpty) Text(detail, style: const TextStyle(color: Colors.black54)),
                  Text(
                    stock > 0 ? '$stock stock mein' : 'Stock khatam',
                    style: TextStyle(color: stock > 0 ? Colors.black54 : Colors.red, fontSize: 13),
                  ),
                  const SizedBox(height: 4),
                  if (p['sale_price'] != null)
                    Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 6, children: [
                      Text('${rupees(p['sale_price'] as num)} / ${p['unit']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text(rupees(p['price'] as num),
                          style: const TextStyle(decoration: TextDecoration.lineThrough, color: Colors.black45)),
                      Text('-${percentText(p['discount_percent'] as num)}% ${p['discount_label']}',
                          style: TextStyle(color: Colors.green.shade700, fontSize: 12, fontWeight: FontWeight.w600)),
                    ])
                  else
                    Text('${rupees(p['price'] as num)} / ${p['unit']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                ],
              ),
            ),
            FilledButton(onPressed: stock > 0 ? () => Cart.instance.add(p) : null, child: const Text('Add')),
          ],
        ),
      ),
    );
  }

  Widget _body() {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!, textAlign: TextAlign.center),
          const SizedBox(height: 12),
          FilledButton(onPressed: _load, child: const Text('Dobara try karo')),
        ]),
      );
    }
    if (_items.isEmpty) return const Center(child: Text('Koi product nahi mila'));
    return ListView.builder(
      padding: const EdgeInsets.all(12),
      itemCount: _items.length,
      itemBuilder: (_, i) => _card(_items[i] as Map<String, dynamic>),
    );
  }

  Widget _offerBanner() {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.fromLTRB(12, 8, 12, 0),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: const Color(0xFFFFE4CC), borderRadius: BorderRadius.circular(12)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final o in _offers)
            Text(
              '🎉 ${o['name']}: ${percentText(o['percent'] as num)}% off (${o['scope']})'
                  '${o['ends_on'] != null ? ' · ${o['ends_on']} tak' : ''}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
        ],
      ),
    );
  }

  Widget _cartBar() {
    return Material(
      elevation: 8,
      color: Colors.white,
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Expanded(
                child: Text('${Cart.instance.count} items · ${rupees(Cart.instance.total)}',
                    style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
              FilledButton(onPressed: _openCart, child: const Text('Cart dekho')),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: TextField(
            controller: _q,
            onChanged: (_) {
              _debounce?.cancel();
              _debounce = Timer(const Duration(milliseconds: 300), _load);
            },
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Pipe, wire, tap dhundo...',
              border: OutlineInputBorder(),
              filled: true,
              fillColor: Colors.white,
            ),
          ),
        ),
        SizedBox(
          height: 44,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            children: [
              _chip('Sab', _cat == null, () {
                _cat = null;
                _load();
              }),
              for (final c in _cats)
                _chip(c['name'] as String, _cat == c['id'], () {
                  _cat = c['id'] as int;
                  _load();
                }),
            ],
          ),
        ),
        if (_offers.isNotEmpty) _offerBanner(),
        Expanded(child: _body()),
        AnimatedBuilder(
          animation: Cart.instance,
          builder: (_, __) => Cart.instance.count == 0 ? const SizedBox.shrink() : _cartBar(),
        ),
      ],
    );
  }
}

class CartSheet extends StatefulWidget {
  final VoidCallback onSent;
  const CartSheet({super.key, required this.onSent});

  @override
  State<CartSheet> createState() => _CartSheetState();
}

class _CartSheetState extends State<CartSheet> {
  final _note = TextEditingController();
  final _firm = TextEditingController();
  final _gstin = TextEditingController();
  bool _busy = false;
  Map<String, dynamic>? _quote;

  @override
  void initState() {
    super.initState();
    Cart.instance.addListener(_refreshQuote);
    _refreshQuote();
  }

  /// Server se is customer ka asli final price (sale + uska apna discount) poochta hai.
  Future<void> _refreshQuote() async {
    if (Cart.instance.lines.isEmpty) {
      if (mounted) setState(() => _quote = null);
      return;
    }
    try {
      final q = await Api.post('/discounts/quote', {
        'items': [for (final l in Cart.instance.lines.values) {'product_id': l.productId, 'qty': l.qty}],
      }) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() => _quote = q);
    } on ApiException catch (_) {}
  }

  Widget _lineInfo(CartLine l) {
    final found = ((_quote?['lines'] as List?) ?? const []).where((x) => x['product_id'] == l.productId).toList();
    if (found.isEmpty) return Text('${l.name}\n${rupees(l.price)} each');
    final x = found.first as Map<String, dynamic>;
    final pct = (x['discount_percent'] as num).toDouble();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(l.name),
        if (pct > 0)
          Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 6, children: [
            Text(rupees(x['mrp'] as num),
                style: const TextStyle(decoration: TextDecoration.lineThrough, color: Colors.black45)),
            Text('${rupees(x['price'] as num)} each', style: const TextStyle(fontWeight: FontWeight.w600)),
            Text('-${percentText(pct)}% ${x['discount_label']}',
                style: TextStyle(color: Colors.green.shade700, fontSize: 12)),
          ])
        else
          Text('${rupees(x['price'] as num)} each'),
      ],
    );
  }

  @override
  void dispose() {
    Cart.instance.removeListener(_refreshQuote);
    _note.dispose();
    _firm.dispose();
    _gstin.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final gst = _gstin.text.trim().toUpperCase();
    if (gst.isNotEmpty && !RegExp(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$').hasMatch(gst)) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('GST number galat hai (15 character, jaise 27AAPFU0939F1ZV)')));
      return;
    }
    setState(() => _busy = true);
    final nav = Navigator.of(context);
    final messenger = ScaffoldMessenger.of(context);
    try {
      await Api.post('/requests', {
        'note': _note.text.trim(),
        'bill_name': _firm.text.trim(),
        'gstin': gst,
        'items': [
          for (final l in Cart.instance.lines.values) {'product_id': l.productId, 'qty': l.qty}
        ],
      });
      Cart.instance.clear();
      nav.pop();
      messenger.showSnackBar(const SnackBar(content: Text('Request shop ko bhej di')));
      widget.onSent();
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message)));
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: AnimatedBuilder(
        animation: Cart.instance,
        builder: (_, __) {
          final lines = Cart.instance.lines.values.toList();
          return SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Meri cart', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                const SizedBox(height: 8),
                if (lines.isEmpty) const Padding(padding: EdgeInsets.all(16), child: Text('Cart khali hai')),
                for (final l in lines)
                  Row(
                    children: [
                      Expanded(child: _lineInfo(l)),
                      IconButton(
                        icon: const Icon(Icons.remove_circle_outline),
                        onPressed: () => Cart.instance.setQty(l.productId, l.qty - 1),
                      ),
                      Text('${l.qty}', style: const TextStyle(fontWeight: FontWeight.w700)),
                      IconButton(
                        icon: const Icon(Icons.add_circle_outline),
                        onPressed: () => Cart.instance.setQty(l.productId, l.qty + 1),
                      ),
                    ],
                  ),
                const Divider(),
                Text('Total: ${rupees((_quote?['total'] as num?) ?? Cart.instance.total)}',
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                if (((_quote?['savings'] as num?) ?? 0) > 0)
                  Text('Aapki bachat: ${rupees(_quote!['savings'] as num)}',
                      style: TextStyle(color: Colors.green.shade700, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                TextField(
                  controller: _note,
                  decoration: const InputDecoration(labelText: 'Koi note (optional)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _firm,
                  decoration: const InputDecoration(labelText: 'Bill pe firm / naam (optional)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _gstin,
                  textCapitalization: TextCapitalization.characters,
                  maxLength: 15,
                  decoration: const InputDecoration(labelText: 'GST number (optional, bill ke liye)', border: OutlineInputBorder()),
                ),
                FilledButton(
                  onPressed: (_busy || lines.isEmpty) ? null : _send,
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                  child: const Text('Request bhejo'),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}