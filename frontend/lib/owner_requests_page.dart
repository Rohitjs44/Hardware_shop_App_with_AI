import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'bill_sheet.dart';
import 'cart.dart';

class OwnerRequestsPage extends StatefulWidget {
  final bool readOnly;
  final VoidCallback? onChanged; // status badalne ke baad (badge refresh ke liye)
  const OwnerRequestsPage({super.key, this.readOnly = false, this.onChanged});

  @override
  State<OwnerRequestsPage> createState() => _OwnerRequestsPageState();
}

class _OwnerRequestsPageState extends State<OwnerRequestsPage> {
  String _filter = '';
  List<dynamic>? _data;
  String? _error;
  Timer? _timer;

  static const _statuses = ['pending', 'accepted', 'ready', 'delivered', 'rejected', 'cancelled'];

  @override
  void initState() {
    super.initState();
    _load();
    _timer = Timer.periodic(const Duration(seconds: 30), (_) => _load());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final path = _filter.isEmpty ? '/requests' : '/requests?status=$_filter';
      final d = (await Api.get(path)) as List;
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

  void _snack(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Future<void> _setStatus(int id, String status, {String note = ''}) async {
    try {
      await Api.patch('/requests/$id/status', {'status': status, 'owner_note': note});
      await _load();
      widget.onChanged?.call();
    } on ApiException catch (e) {
      _snack(e.message);
    }
  }

  Future<void> _reject(int id) async {
    final c = TextEditingController();
    final note = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Reject ka karan (optional)'),
        content: TextField(controller: c, autofocus: true),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Wapas')),
          FilledButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: const Text('Reject karo')),
        ],
      ),
    );
    if (note == null) return;
    await _setStatus(id, 'rejected', note: note);
  }

  Color _statusColor(String s) {
    if (s == 'pending') return const Color(0xFFFFE4CC);
    if (s == 'accepted' || s == 'ready') return const Color(0xFFCFEFE6);
    if (s == 'delivered') return const Color(0xFFCDE8C8);
    return const Color(0xFFF3D2D2);
  }

  List<Widget> _actions(Map<String, dynamic> r) {
    if (widget.readOnly) return [];
    final id = r['id'] as int;
    switch (r['status'] as String) {
      case 'pending':
        return [
          OutlinedButton(onPressed: () => _reject(id), child: const Text('Reject')),
          const SizedBox(width: 8),
          FilledButton(onPressed: () => _setStatus(id, 'accepted'), child: const Text('Accept')),
        ];
      case 'accepted':
        return [FilledButton(onPressed: () => _setStatus(id, 'ready'), child: const Text('Ready hai'))];
      case 'ready':
        return [FilledButton(onPressed: () => _setStatus(id, 'delivered'), child: const Text('Delivered'))];
      default:
        return [];
    }
  }

  Widget _card(Map<String, dynamic> r) {
    final status = r['status'] as String;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Text('#${r['id']} · Customer ${r['customer_id']}', style: const TextStyle(fontWeight: FontWeight.w700)),
              const Spacer(),
              Chip(label: Text(status), backgroundColor: _statusColor(status), visualDensity: VisualDensity.compact),
            ]),
            for (final i in r['items'] as List)
              Text(itemLine(i),
                  style: const TextStyle(color: Colors.black54)),
            const SizedBox(height: 8),
            Row(children: [
              Expanded(child: Text(rupees(r['total'] as num), style: const TextStyle(fontWeight: FontWeight.w700))),
              if (!widget.readOnly && const ['accepted', 'ready', 'delivered'].contains(status))
                TextButton.icon(
                  onPressed: () => showBillSheet(context, r, owner: true),
                  icon: const Icon(Icons.receipt_long, size: 18),
                  label: const Text('Bill'),
                ),
              ..._actions(r),
            ]),
            if (((r['gstin'] as String?) ?? '').isNotEmpty || ((r['bill_name'] as String?) ?? '').isNotEmpty)
              Text('Bill: ${r['bill_name'] ?? ''} ${r['gstin'] ?? ''}'.trim(), style: const TextStyle(color: Colors.black54)),
            if ((r['note'] as String).isNotEmpty) Text('Note: ${r['note']}', style: const TextStyle(color: Colors.black54)),
            if ((r['owner_note'] as String).isNotEmpty) Text('Aapka note: ${r['owner_note']}', style: const TextStyle(color: Colors.black54)),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final filter = Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
      child: DropdownButton<String>(
        value: _filter,
        isExpanded: true,
        items: [
          const DropdownMenuItem(value: '', child: Text('Saari requests')),
          for (final s in _statuses) DropdownMenuItem(value: s, child: Text(s)),
        ],
        onChanged: (v) {
          setState(() {
            _filter = v ?? '';
            _data = null;
          });
          _load();
        },
      ),
    );

    Widget body;
    if (_error != null && _data == null) {
      body = Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!),
          const SizedBox(height: 12),
          FilledButton(onPressed: _load, child: const Text('Dobara try karo')),
        ]),
      );
    } else if (_data == null) {
      body = const Center(child: CircularProgressIndicator());
    } else {
      body = RefreshIndicator(
        onRefresh: _load,
        child: _data!.isEmpty
            ? ListView(children: const [SizedBox(height: 160), Center(child: Text('Koi request nahi'))])
            : ListView.builder(
          padding: const EdgeInsets.all(12),
          itemCount: _data!.length,
          itemBuilder: (_, i) => _card(_data![i] as Map<String, dynamic>),
        ),
      );
    }
    return Column(children: [filter, Expanded(child: body)]);
  }
}