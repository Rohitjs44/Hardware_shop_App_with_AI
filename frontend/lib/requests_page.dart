import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'bill_sheet.dart';
import 'cart.dart';

class MyRequestsPage extends StatefulWidget {
  const MyRequestsPage({super.key});

  @override
  State<MyRequestsPage> createState() => _MyRequestsPageState();
}

class _MyRequestsPageState extends State<MyRequestsPage> {
  List<dynamic>? _data;
  String? _error;
  Timer? _timer;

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
      final d = (await Api.get('/requests/mine')) as List;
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

  Future<void> _cancel(int id) async {
    try {
      await Api.patch('/requests/$id/cancel');
      await _load();
    } on ApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Color _statusColor(String s) {
    if (s == 'pending') return const Color(0xFFFFE4CC);
    if (s == 'accepted' || s == 'ready') return const Color(0xFFCFEFE6);
    if (s == 'delivered') return const Color(0xFFCDE8C8);
    return const Color(0xFFF3D2D2);
  }

  Widget _card(Map<String, dynamic> r) {
    final status = r['status'] as String;
    final items = r['items'] as List;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Text('#${r['id']}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
              const Spacer(),
              Chip(label: Text(status), backgroundColor: _statusColor(status), visualDensity: VisualDensity.compact),
            ]),
            for (final i in items)
              Text(itemLine(i),
                  style: const TextStyle(color: Colors.black54)),
            const SizedBox(height: 8),
            Row(children: [
              Expanded(child: Text(rupees(r['total'] as num), style: const TextStyle(fontWeight: FontWeight.w700))),
              if (const ['accepted', 'ready', 'delivered'].contains(status))
                TextButton.icon(
                  onPressed: () => showBillSheet(context, r, owner: false),
                  icon: const Icon(Icons.receipt_long, size: 18),
                  label: const Text('Bill'),
                ),
              if (status == 'pending') OutlinedButton(onPressed: () => _cancel(r['id'] as int), child: const Text('Cancel')),
            ]),
            if ((r['note'] as String).isNotEmpty) Text('Note: ${r['note']}', style: const TextStyle(color: Colors.black54)),
            if ((r['owner_note'] as String).isNotEmpty) Text('Shop: ${r['owner_note']}', style: const TextStyle(color: Colors.black54)),
          ],
        ),
      ),
    );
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
          ? ListView(children: const [
        SizedBox(height: 200),
        Center(child: Text('Abhi koi request nahi.\nProducts tab se items add karo.', textAlign: TextAlign.center)),
      ])
          : ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: _data!.length,
        itemBuilder: (_, i) => _card(_data![i] as Map<String, dynamic>),
      ),
    );
  }
}