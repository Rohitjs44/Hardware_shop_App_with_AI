import 'package:flutter/material.dart';

import 'api.dart';
import 'cart.dart';
import 'owner_products_page.dart' show editStock;

/// Dashboard: do tab, Sales (bikri) aur Products (availability ke saath).
class DashboardPage extends StatelessWidget {
  final bool canEdit; // owner stock badal sakta hai, developer sirf dekhta hai
  const DashboardPage({super.key, this.canEdit = false});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Column(
        children: [
          const TabBar(tabs: [Tab(text: 'Sales'), Tab(text: 'Products')]),
          Expanded(
            child: TabBarView(children: [const SalesDashboard(), ProductDashboard(canEdit: canEdit)]),
          ),
        ],
      ),
    );
  }
}

Widget _section(String title, Widget child) {
  return Card(
    margin: const EdgeInsets.only(bottom: 12),
    child: Padding(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
          const SizedBox(height: 8),
          child,
        ],
      ),
    ),
  );
}

class _Kpi extends StatelessWidget {
  final String label;
  final String value;
  final double width;
  final Color? color;
  const _Kpi(this.label, this.value, {required this.width, this.color});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: width,
      child: Card(
        margin: EdgeInsets.zero,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(value, style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: color)),
              const SizedBox(height: 2),
              Text(label, style: const TextStyle(fontSize: 12, color: Colors.black54)),
            ],
          ),
        ),
      ),
    );
  }
}

class _Retry extends StatelessWidget {
  final String message;
  final VoidCallback onTap;
  const _Retry(this.message, this.onTap);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(children: [
        Text(message, textAlign: TextAlign.center),
        const SizedBox(height: 12),
        FilledButton(onPressed: onTap, child: const Text('Dobara try karo')),
      ]),
    );
  }
}

// ---------------------------------------------------------------- Sales
class SalesDashboard extends StatefulWidget {
  const SalesDashboard({super.key});

  @override
  State<SalesDashboard> createState() => _SalesDashboardState();
}

class _SalesDashboardState extends State<SalesDashboard> {
  static const _periods = {'today': 'Aaj', '7d': '7 din', '30d': '30 din', '90d': '90 din'};
  String _period = '7d';
  Map<String, dynamic>? _d;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final d = (await Api.get('/dashboard/sales?period=$_period')) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _d = d;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    }
  }

  List<Widget> _content(Map<String, dynamic> d) {
    final status = d['status_counts'] as Map<String, dynamic>;
    final top = d['top_products'] as List;
    return [
      LayoutBuilder(builder: (_, c) {
        final w = (c.maxWidth - 8) / 2;
        return Wrap(spacing: 8, runSpacing: 8, children: [
          _Kpi('Bikri (delivered)', rupees(d['revenue'] as num), width: w, color: Colors.green.shade700),
          _Kpi('Orders', '${d['orders']}', width: w),
          _Kpi('Average order', rupees(d['avg_order'] as num), width: w),
          _Kpi('Chal rahi requests ka maal', rupees(d['in_progress_value'] as num), width: w),
        ]);
      }),
      const SizedBox(height: 12),
      _section('Roz ki bikri', _BarChart(d['by_day'] as List)),
      _section(
        'Sabse zyada bikne wale',
        top.isEmpty
            ? const Text('Abhi koi bikri nahi')
            : Column(children: [
          for (final t in top)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: Text(t['name'] as String),
              subtitle: Text('${t['qty']} bike'),
              trailing: Text(rupees(t['revenue'] as num), style: const TextStyle(fontWeight: FontWeight.w700)),
            ),
        ]),
      ),
      _section(
        'Requests ki halat (is period mein aayi)',
        status.isEmpty
            ? const Text('Koi request nahi')
            : Wrap(spacing: 8, runSpacing: 4, children: [
          for (final e in status.entries) Chip(label: Text('${e.key}: ${e.value}')),
        ]),
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final d = _d;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Wrap(spacing: 8, children: [
            for (final e in _periods.entries)
              ChoiceChip(
                label: Text(e.value),
                selected: _period == e.key,
                onSelected: (_) {
                  setState(() => _period = e.key);
                  _load();
                },
              ),
          ]),
          const SizedBox(height: 12),
          if (_error != null && d == null)
            _Retry(_error!, _load)
          else if (d == null)
            const Center(child: Padding(padding: EdgeInsets.all(32), child: CircularProgressIndicator()))
          else
            ..._content(d),
        ],
      ),
    );
  }
}

class _BarChart extends StatelessWidget {
  final List<dynamic> days;
  const _BarChart(this.days);

  String _short(String iso) {
    final p = iso.split('-');
    return '${p[2]}/${p[1]}';
  }

  @override
  Widget build(BuildContext context) {
    final vals = [for (final d in days) (d['revenue'] as num).toDouble()];
    final maxV = vals.fold<double>(0, (a, b) => b > a ? b : a);
    if (maxV == 0) {
      return const Padding(padding: EdgeInsets.all(24), child: Center(child: Text('Is period mein koi bikri nahi')));
    }
    final color = Theme.of(context).colorScheme.primary;
    return Column(
      children: [
        SizedBox(
          height: 140,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              for (var i = 0; i < vals.length; i++)
                Expanded(
                  child: Tooltip(
                    message: '${_short(days[i]['date'] as String)}: ${rupees(vals[i])}',
                    child: Container(
                      margin: EdgeInsets.symmetric(horizontal: vals.length > 31 ? 0.5 : 2),
                      height: vals[i] == 0 ? 2 : 140 * vals[i] / maxV,
                      decoration: BoxDecoration(
                        color: vals[i] == 0 ? Colors.black12 : color,
                        borderRadius: const BorderRadius.vertical(top: Radius.circular(3)),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(_short(days.first['date'] as String), style: const TextStyle(fontSize: 11)),
              Text('Sabse zyada: ${rupees(maxV)}', style: const TextStyle(fontSize: 11)),
              Text(_short(days.last['date'] as String), style: const TextStyle(fontSize: 11)),
            ],
          ),
        ),
      ],
    );
  }
}

// ------------------------------------------------------------- Products
class ProductDashboard extends StatefulWidget {
  final bool canEdit;
  const ProductDashboard({super.key, this.canEdit = false});

  @override
  State<ProductDashboard> createState() => _ProductDashboardState();
}

class _ProductDashboardState extends State<ProductDashboard> {
  static const _filters = {'all': 'Sab', 'ok': 'Available', 'low': 'Kam stock', 'out': 'Stock khatam'};
  static const _labels = {'ok': 'Available', 'low': 'Kam stock', 'out': 'Stock khatam'};
  static const _colors = {'ok': Color(0xFFCDE8C8), 'low': Color(0xFFFFE4CC), 'out': Color(0xFFF3D2D2)};
  String _status = 'all';
  Map<String, dynamic>? _sum;
  List<dynamic>? _items;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final r = await Future.wait([
        Api.get('/dashboard/products'),
        Api.get('/dashboard/availability?status=$_status'),
      ]);
      if (!mounted) return;
      setState(() {
        _sum = r[0] as Map<String, dynamic>;
        _items = r[1] as List;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    }
  }

  Widget _item(Map<String, dynamic> p) {
    final a = p['availability'] as String;
    final detail = '${p['brand'] ?? ''} ${p['size'] ?? ''}'.trim();
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 8, 10),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(p['name'] as String, style: const TextStyle(fontWeight: FontWeight.w600)),
                  if (detail.isNotEmpty) Text(detail, style: const TextStyle(color: Colors.black54, fontSize: 13)),
                  Text('${p['category']} · ${rupees(p['price'] as num)} / ${p['unit']}',
                      style: const TextStyle(color: Colors.black54, fontSize: 13)),
                ],
              ),
            ),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Chip(
                  label: Text(_labels[a] ?? a),
                  backgroundColor: _colors[a],
                  visualDensity: VisualDensity.compact,
                ),
                Text('Stock: ${p['stock_qty']}', style: const TextStyle(fontWeight: FontWeight.w700)),
              ],
            ),
            if (widget.canEdit)
              IconButton(
                icon: const Icon(Icons.edit_outlined),
                tooltip: 'Stock badlo',
                onPressed: () async {
                  if (await editStock(context, p)) _load();
                },
              ),
          ],
        ),
      ),
    );
  }

  List<Widget> _content(Map<String, dynamic> s, List<dynamic> items) {
    final cats = s['by_category'] as List;
    return [
      LayoutBuilder(builder: (_, c) {
        final w = (c.maxWidth - 8) / 2;
        return Wrap(spacing: 8, runSpacing: 8, children: [
          _Kpi('Kul products', '${s['total']}', width: w),
          _Kpi('Available', '${s['ok']}', width: w, color: Colors.green.shade700),
          _Kpi('Kam stock', '${s['low']}', width: w, color: Colors.orange.shade800),
          _Kpi('Stock khatam', '${s['out']}', width: w, color: Colors.red.shade700),
        ]);
      }),
      const SizedBox(height: 8),
      _section(
        'Stock ki keemat',
        Text('${rupees(s['stock_value'] as num)}  (hidden products: ${s['hidden']})',
            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
      ),
      if (cats.isNotEmpty)
        _section(
          'Category ke hisaab se',
          Column(children: [
            for (final c in cats)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(c['category'] as String),
                subtitle: Text('${c['total']} products'),
                trailing: Text('kam: ${c['low']} · khatam: ${c['out']}'),
              ),
          ]),
        ),
      const Padding(
        padding: EdgeInsets.only(bottom: 8),
        child: Text('Availability', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
      ),
      Wrap(spacing: 8, children: [
        for (final e in _filters.entries)
          ChoiceChip(
            label: Text(e.value),
            selected: _status == e.key,
            onSelected: (_) {
              setState(() => _status = e.key);
              _load();
            },
          ),
      ]),
      const SizedBox(height: 8),
      if (items.isEmpty)
        const Padding(padding: EdgeInsets.all(24), child: Center(child: Text('Is filter mein koi product nahi')))
      else
        for (final p in items) _item(p as Map<String, dynamic>),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final s = _sum;
    final items = _items;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          if (_error != null && s == null)
            _Retry(_error!, _load)
          else if (s == null || items == null)
            const Center(child: Padding(padding: EdgeInsets.all(32), child: CircularProgressIndicator()))
          else
            ..._content(s, items),
        ],
      ),
    );
  }
}