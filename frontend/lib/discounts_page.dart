import 'package:flutter/material.dart';

import 'api.dart';
import 'cart.dart' show percentText;

/// Sirf owner ke liye. Sale/Festival discount sabko dikhta hai; Khaas customer wala sirf yahan dikhta hai.
class DiscountsPage extends StatefulWidget {
  const DiscountsPage({super.key});

  @override
  State<DiscountsPage> createState() => _DiscountsPageState();
}

class _DiscountsPageState extends State<DiscountsPage> with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(length: 2, vsync: this);
  List<dynamic>? _all;
  List<dynamic> _cats = [];
  String? _error;

  @override
  void initState() {
    super.initState();
    _tabs.addListener(() => setState(() {}));
    _load();
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final r = await Future.wait([Api.get('/discounts'), Api.get('/categories')]);
      if (!mounted) return;
      setState(() {
        _all = r[0] as List;
        _cats = r[1] as List;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    }
  }

  void _snack(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Future<void> _toggle(Map<String, dynamic> d, bool on) async {
    try {
      await Api.patch('/discounts/${d['id']}', {'is_active': on});
      await _load();
    } on ApiException catch (e) {
      _snack(e.message);
    }
  }

  Future<void> _delete(Map<String, dynamic> d) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('${d['name']} hatayein?'),
        content: const Text('Purane orders ke price nahi badlenge. Aage se ye discount nahi lagega.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Wapas')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Hatao')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await Api.delete('/discounts/${d['id']}');
      await _load();
    } on ApiException catch (e) {
      _snack(e.message);
    }
  }

  Future<void> _add() async {
    final kind = _tabs.index == 0 ? 'public' : 'customer';
    final added = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _DiscountForm(kind: kind, cats: _cats),
    );
    if (added == true) {
      _snack('Discount ban gaya');
      _load();
    }
  }

  Widget _card(Map<String, dynamic> d) {
    final cust = d['customer'] as Map<String, dynamic>?;
    final dates = [
      if (d['starts_on'] != null) '${d['starts_on']} se',
      if (d['ends_on'] != null) '${d['ends_on']} tak',
    ].join(' ');
    final running = d['running'] == true;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        isThreeLine: true,
        title: Text('${d['name']} · ${percentText(d['percent'] as num)}%', style: const TextStyle(fontWeight: FontWeight.w700)),
        subtitle: Text([
          if (cust != null) '${(cust['name'] as String).isEmpty ? '' : '${cust['name']} · '}${cust['phone']}',
          d['scope_label'] as String,
          if (dates.isNotEmpty) dates,
          running ? 'Abhi chal raha hai' : 'Abhi lagu nahi',
        ].join('\n')),
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          Switch(value: d['is_active'] as bool, onChanged: (v) => _toggle(d, v)),
          IconButton(icon: const Icon(Icons.delete_outline), tooltip: 'Hatao', onPressed: () => _delete(d)),
        ]),
      ),
    );
  }

  Widget _list(String kind, String hint) {
    final items = (_all ?? []).where((d) => d['kind'] == kind).toList();
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            margin: const EdgeInsets.only(bottom: 10),
            decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.05), borderRadius: BorderRadius.circular(10)),
            child: Text(hint, style: const TextStyle(fontSize: 13)),
          ),
          if (items.isEmpty)
            const Padding(padding: EdgeInsets.all(32), child: Center(child: Text('Abhi koi discount nahi. Neeche "Naya discount" dabao.')))
          else
            for (final d in items) _card(d as Map<String, dynamic>),
          const SizedBox(height: 70),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Discounts'),
        bottom: TabBar(controller: _tabs, tabs: const [Tab(text: 'Sale / Festival'), Tab(text: 'Khaas customer')]),
      ),
      floatingActionButton: FloatingActionButton.extended(onPressed: _add, icon: const Icon(Icons.add), label: const Text('Naya discount')),
      body: _error != null && _all == null
          ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(_error!)))
          : _all == null
          ? const Center(child: CircularProgressIndicator())
          : TabBarView(controller: _tabs, children: [
        _list('public', 'Ye discount sabhi customers ko dikhta hai: product ke saath purana price kata hua aur naya price. Jaise Diwali Sale.'),
        _list('customer', 'Ye sirf aapko dikhta hai. Doosre customer ko kuch nahi dikhta. Wo customer apne cart, request aur bill mein sirf apna final price dekhta hai. Sale aur khaas discount dono ho to jo zyada hai wahi lagta hai.'),
      ]),
    );
  }
}

class _DiscountForm extends StatefulWidget {
  final String kind; // 'public' ya 'customer'
  final List<dynamic> cats;
  const _DiscountForm({required this.kind, required this.cats});

  @override
  State<_DiscountForm> createState() => _DiscountFormState();
}

class _DiscountFormState extends State<_DiscountForm> {
  final _name = TextEditingController();
  final _pct = TextEditingController();
  final _search = TextEditingController();
  String _scope = 'all';
  int? _catId;
  DateTime? _start;
  DateTime? _end;
  Map<String, dynamic>? _cust;
  List<dynamic> _results = [];
  bool _busy = false;
  String? _err;

  @override
  void dispose() {
    _name.dispose();
    _pct.dispose();
    _search.dispose();
    super.dispose();
  }

  String _d(DateTime d) => d.toIso8601String().substring(0, 10);

  Future<void> _pick(bool start) async {
    final now = DateTime.now();
    final d = await showDatePicker(
      context: context,
      initialDate: (start ? _start : _end) ?? now,
      firstDate: now.subtract(const Duration(days: 1)),
      lastDate: now.add(const Duration(days: 730)),
    );
    if (d != null) setState(() => start ? _start = d : _end = d);
  }

  Future<void> _find() async {
    try {
      final r = await Api.get('/discounts/customer-search?query=${Uri.encodeQueryComponent(_search.text.trim())}') as List;
      if (!mounted) return;
      setState(() => _results = r);
    } on ApiException catch (e) {
      if (mounted) setState(() => _err = e.message);
    }
  }

  Future<void> _save() async {
    final pct = double.tryParse(_pct.text.trim());
    if (_name.text.trim().isEmpty || pct == null || pct <= 0 || pct > 90) {
      setState(() => _err = 'Naam aur 1 se 90 ke beech discount % zaroori hai');
      return;
    }
    if (widget.kind == 'customer' && _cust == null) {
      setState(() => _err = 'Customer chuno');
      return;
    }
    if (_scope == 'category' && _catId == null) {
      setState(() => _err = 'Category chuno');
      return;
    }
    if (_start != null && _end != null && _end!.isBefore(_start!)) {
      setState(() => _err = 'Khatam ki tareekh shuru se pehle nahi ho sakti');
      return;
    }
    setState(() {
      _busy = true;
      _err = null;
    });
    try {
      await Api.post('/discounts', {
        'kind': widget.kind,
        'name': _name.text.trim(),
        'percent': pct,
        'customer_id': widget.kind == 'customer' ? _cust!['id'] : null,
        'scope': _scope,
        'scope_id': _scope == 'category' ? _catId : null,
        'starts_on': _start == null ? null : _d(_start!),
        'ends_on': _end == null ? null : _d(_end!),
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

  @override
  Widget build(BuildContext context) {
    final isPublic = widget.kind == 'public';
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(isPublic ? 'Naya sale / festival discount' : 'Khaas customer ka discount',
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            const SizedBox(height: 12),
            if (!isPublic) ...[
              if (_cust != null)
                Card(
                  child: ListTile(
                    title: Text('${_cust!['name']}'.isEmpty ? '${_cust!['phone']}' : '${_cust!['name']} · ${_cust!['phone']}'),
                    trailing: IconButton(icon: const Icon(Icons.close), onPressed: () => setState(() => _cust = null)),
                  ),
                )
              else ...[
                TextField(
                  controller: _search,
                  onSubmitted: (_) => _find(),
                  decoration: InputDecoration(
                    labelText: 'Customer dhundo (naam ya phone)',
                    border: const OutlineInputBorder(),
                    suffixIcon: IconButton(icon: const Icon(Icons.search), onPressed: _find),
                  ),
                ),
                for (final c in _results)
                  ListTile(
                    dense: true,
                    title: Text('${c['name']}'.isEmpty ? '${c['phone']}' : '${c['name']} · ${c['phone']}'),
                    onTap: () => setState(() => _cust = c as Map<String, dynamic>),
                  ),
              ],
              const SizedBox(height: 8),
            ],
            TextField(
              controller: _name,
              decoration: InputDecoration(
                labelText: isPublic ? 'Naam (jaise Diwali Sale)' : 'Apne liye naam (jaise Ramesh regular)',
                helperText: isPublic ? 'Ye naam customers ko dikhega' : 'Ye naam customer ko nahi dikhta',
                border: const OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _pct,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: const InputDecoration(labelText: 'Discount %', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              initialValue: _scope,
              decoration: const InputDecoration(labelText: 'Kis par lagega', border: OutlineInputBorder()),
              items: const [
                DropdownMenuItem(value: 'all', child: Text('Sab products')),
                DropdownMenuItem(value: 'category', child: Text('Ek category')),
              ],
              onChanged: (v) => setState(() => _scope = v ?? 'all'),
            ),
            if (_scope == 'category') ...[
              const SizedBox(height: 8),
              DropdownButtonFormField<int>(
                hint: const Text('Category'),
                decoration: const InputDecoration(border: OutlineInputBorder()),
                items: [for (final c in widget.cats) DropdownMenuItem(value: c['id'] as int, child: Text(c['name'] as String))],
                onChanged: (v) => setState(() => _catId = v),
              ),
            ],
            const SizedBox(height: 8),
            Row(children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: () => _pick(true),
                  child: Text(_start == null ? 'Shuru (optional)' : _d(_start!)),
                ),
              ),
              if (_start != null) IconButton(icon: const Icon(Icons.close), onPressed: () => setState(() => _start = null)),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton(
                  onPressed: () => _pick(false),
                  child: Text(_end == null ? 'Khatam (optional)' : _d(_end!)),
                ),
              ),
              if (_end != null) IconButton(icon: const Icon(Icons.close), onPressed: () => setState(() => _end = null)),
            ]),
            if (_err != null)
              Padding(padding: const EdgeInsets.only(top: 8), child: Text(_err!, style: const TextStyle(color: Colors.red))),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: _busy ? null : _save,
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
              child: const Text('Save karo'),
            ),
          ],
        ),
      ),
    );
  }
}