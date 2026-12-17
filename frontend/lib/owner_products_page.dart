import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'cart.dart';

Future<String?> askValue(BuildContext context, String title, String initial) {
  final c = TextEditingController(text: initial);
  return showDialog<String>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: TextField(
        controller: c,
        autofocus: true,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Wapas')),
        FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: const Text('Save')),
      ],
    ),
  );
}

void _snack(BuildContext context, String m) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
}

Future<bool> editPrice(BuildContext context, Map<String, dynamic> p) async {
  final v = await askValue(context, 'Naya price', '${p['price']}');
  final price = double.tryParse(v ?? '');
  if (price == null || price <= 0) return false;
  try {
    await Api.patch('/products/${p['id']}/price', {'price': price});
    return true;
  } on ApiException catch (e) {
    if (context.mounted) _snack(context, e.message);
    return false;
  }
}

Future<bool> editStock(BuildContext context, Map<String, dynamic> p) async {
  final v = await askValue(context, 'Naya stock', '${p['stock_qty']}');
  final qty = int.tryParse(v ?? '');
  if (qty == null || qty < 0) return false;
  try {
    await Api.patch('/products/${p['id']}/stock', {'stock_qty': qty});
    return true;
  } on ApiException catch (e) {
    if (context.mounted) _snack(context, e.message);
    return false;
  }
}

Future<bool> hideProduct(BuildContext context, Map<String, dynamic> p) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text('${p['name']} hide karein?'),
      content: const Text('Customer ko ye product nahi dikhega. Purani requests safe rehengi.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Wapas')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Hide karo')),
      ],
    ),
  );
  if (ok != true) return false;
  try {
    await Api.delete('/products/${p['id']}');
    return true;
  } on ApiException catch (e) {
    if (context.mounted) _snack(context, e.message);
    return false;
  }
}

class OwnerProductsPage extends StatefulWidget {
  const OwnerProductsPage({super.key});

  @override
  State<OwnerProductsPage> createState() => _OwnerProductsPageState();
}

class _OwnerProductsPageState extends State<OwnerProductsPage> {
  final _q = TextEditingController();
  Timer? _debounce;
  List<dynamic> _cats = [];
  List<dynamic> _items = [];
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
    await _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final path = '/products?limit=100&query=${Uri.encodeQueryComponent(_q.text.trim())}';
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

  Future<void> _addProduct() async {
    final added = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _ProductForm(cats: _cats),
    );
    if (added == true) {
      if (!mounted) return;
      _snack(context, 'Product add ho gaya');
      _load();
    }
  }

  Widget _card(Map<String, dynamic> p) {
    final stock = p['stock_qty'] as int;
    final low = stock <= (p['low_stock_limit'] as int);
    final hidden = p['is_active'] == false;
    final detail = '${p['brand'] ?? ''} ${p['size'] ?? ''}'.trim();
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 4, 10),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${p['name']}${hidden ? '  (hidden)' : ''}', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 16)),
                  if (detail.isNotEmpty) Text(detail, style: const TextStyle(color: Colors.black54)),
                  Text('Stock: $stock', style: TextStyle(color: low ? Colors.red : Colors.black54, fontSize: 13)),
                  Text('${rupees(p['price'] as num)} / ${p['unit']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                ],
              ),
            ),
            PopupMenuButton<String>(
              onSelected: (v) async {
                var changed = false;
                if (v == 'price') {
                  changed = await editPrice(context, p);
                } else if (v == 'stock') {
                  changed = await editStock(context, p);
                } else if (v == 'hide') {
                  changed = await hideProduct(context, p);
                }
                if (changed) _load();
              },
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'price', child: Text('Price badlo')),
                PopupMenuItem(value: 'stock', child: Text('Stock badlo')),
                PopupMenuItem(value: 'hide', child: Text('Hide karo')),
              ],
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    Widget body;
    if (_loading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (_error != null) {
      body = Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!),
          const SizedBox(height: 12),
          FilledButton(onPressed: _load, child: const Text('Dobara try karo')),
        ]),
      );
    } else if (_items.isEmpty) {
      body = const Center(child: Text('Koi product nahi. "Naya product" se add karo.'));
    } else {
      body = ListView.builder(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 80),
        itemCount: _items.length,
        itemBuilder: (_, i) => _card(_items[i] as Map<String, dynamic>),
      );
    }
    return Scaffold(
      backgroundColor: Colors.transparent,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _addProduct,
        icon: const Icon(Icons.add),
        label: const Text('Naya product'),
      ),
      body: Column(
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
                hintText: 'Product dhundo...',
                border: OutlineInputBorder(),
                filled: true,
                fillColor: Colors.white,
              ),
            ),
          ),
          Expanded(child: body),
        ],
      ),
    );
  }
}

class _ProductForm extends StatefulWidget {
  final List<dynamic> cats;
  const _ProductForm({required this.cats});

  @override
  State<_ProductForm> createState() => _ProductFormState();
}

class _ProductFormState extends State<_ProductForm> {
  final _name = TextEditingController();
  final _brand = TextEditingController();
  final _size = TextEditingController();
  final _price = TextEditingController();
  final _stock = TextEditingController(text: '0');
  final _limit = TextEditingController(text: '5');
  int? _cat;
  String _unit = 'piece';
  bool _busy = false;
  String? _err;

  @override
  void dispose() {
    for (final c in [_name, _brand, _size, _price, _stock, _limit]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final price = double.tryParse(_price.text.trim());
    if (_name.text.trim().isEmpty || price == null || price <= 0 || _cat == null) {
      setState(() => _err = 'Naam, category aur sahi price zaroori hai');
      return;
    }
    setState(() {
      _busy = true;
      _err = null;
    });
    try {
      await Api.post('/products', {
        'name': _name.text.trim(),
        'brand': _brand.text.trim(),
        'category_id': _cat,
        'size': _size.text.trim(),
        'unit': _unit,
        'price': price,
        'stock_qty': int.tryParse(_stock.text.trim()) ?? 0,
        'low_stock_limit': int.tryParse(_limit.text.trim()) ?? 5,
      });
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _busy = false;
          _err = e.message;
        });
      }
    }
  }

  Widget _field(TextEditingController c, String label, {bool number = false}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: TextField(
        controller: c,
        keyboardType: number ? const TextInputType.numberWithOptions(decimal: true) : TextInputType.text,
        decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Naya product', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            const SizedBox(height: 12),
            _field(_name, 'Naam'),
            _field(_brand, 'Brand'),
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: DropdownButtonFormField<int>(
                hint: const Text('Category'),
                decoration: const InputDecoration(border: OutlineInputBorder()),
                items: [
                  for (final c in widget.cats) DropdownMenuItem(value: c['id'] as int, child: Text(c['name'] as String)),
                ],
                onChanged: (v) => setState(() => _cat = v),
              ),
            ),
            _field(_size, 'Size (jaise 3/4 inch, 90m)'),
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: DropdownButtonFormField<String>(
                initialValue: _unit,
                decoration: const InputDecoration(labelText: 'Unit', border: OutlineInputBorder()),
                items: [for (final u in ['piece', 'meter', 'kg', 'box', 'coil']) DropdownMenuItem(value: u, child: Text(u))],
                onChanged: (v) => setState(() => _unit = v ?? 'piece'),
              ),
            ),
            _field(_price, 'Price (₹)', number: true),
            _field(_stock, 'Stock', number: true),
            _field(_limit, 'Low stock limit', number: true),
            if (_err != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(_err!, style: const TextStyle(color: Colors.red))),
            FilledButton(
              onPressed: _busy ? null : _save,
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
  }
}

class LowStockPage extends StatefulWidget {
  const LowStockPage({super.key});

  @override
  State<LowStockPage> createState() => _LowStockPageState();
}

class _LowStockPageState extends State<LowStockPage> {
  List<dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final d = (await Api.get('/products/low-stock')) as List;
      if (!mounted) return;
      setState(() {
        _data = d;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_error != null && _data == null) {
      return Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!),
          const SizedBox(height: 12),
          FilledButton(onPressed: _load, child: const Text('Dobara try karo')),
        ]),
      );
    }
    if (_data == null) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(
      onRefresh: _load,
      child: _data!.isEmpty
          ? ListView(children: const [SizedBox(height: 160), Center(child: Text('Sab products ka stock theek hai'))])
          : ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: _data!.length,
        itemBuilder: (_, i) {
          final p = _data![i] as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              title: Text(p['name'] as String),
              subtitle: Text('Sirf ${p['stock_qty']} bacha (limit ${p['low_stock_limit']})'),
              trailing: FilledButton(
                onPressed: () async {
                  if (await editStock(context, p)) _load();
                },
                child: const Text('Stock'),
              ),
            ),
          );
        },
      ),
    );
  }
}