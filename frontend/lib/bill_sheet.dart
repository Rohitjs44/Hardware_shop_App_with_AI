import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'cart.dart';

/// Bill ke print ke format. Owner khud chunta hai ki kaunsa format print karna hai.
const billFormats = {
  'a4': 'A4 (210 x 297 mm)',
  'a5': 'A5 (148 x 210 mm)',
  'letter': 'Letter (8.5 x 11 in)',
  'thermal80': 'Thermal 80 mm (receipt roll)',
  'thermal58': 'Micro / Thermal 58 mm',
};

final _gstRe = RegExp(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$');

Future<void> showBillSheet(BuildContext context, Map<String, dynamic> request, {required bool owner}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => _BillSheet(request: request, owner: owner),
  );
}

class _BillSheet extends StatefulWidget {
  final Map<String, dynamic> request;
  final bool owner;
  const _BillSheet({required this.request, required this.owner});

  @override
  State<_BillSheet> createState() => _BillSheetState();
}

class _BillSheetState extends State<_BillSheet> {
  Map<String, dynamic>? _bill;
  bool _loading = true;
  bool _busy = false;
  bool _editing = false;
  String? _error;
  String _format = 'a4';
  final _name = TextEditingController();
  final _gstin = TextEditingController();
  final _address = TextEditingController();
  final _note = TextEditingController();

  @override
  void initState() {
    super.initState();
    _name.text = (widget.request['bill_name'] as String?) ?? '';
    _gstin.text = (widget.request['gstin'] as String?) ?? '';
    _init();
  }

  @override
  void dispose() {
    for (final c in [_name, _gstin, _address, _note]) {
      c.dispose();
    }
    super.dispose();
  }

  void _fill(Map<String, dynamic> b) {
    _name.text = (b['customer_name'] as String?) ?? '';
    _gstin.text = (b['customer_gstin'] as String?) ?? '';
    _address.text = (b['customer_address'] as String?) ?? '';
    _note.text = (b['note'] as String?) ?? '';
  }

  Future<void> _init() async {
    try {
      if (widget.owner) {
        try {
          final s = await Api.get('/bills/settings') as Map;
          _format = (s['default_format'] as String?) ?? 'a4';
        } on ApiException catch (_) {}
      }
      final b = await Api.get('/bills/request/${widget.request['id']}') as Map<String, dynamic>;
      _fill(b);
      if (!mounted) return;
      setState(() {
        _bill = b;
        _loading = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        if (e.status != 404) _error = e.message;
      });
    }
  }

  void _snack(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Map<String, dynamic>? _formBody() {
    final gst = _gstin.text.trim().toUpperCase();
    if (gst.isNotEmpty && !_gstRe.hasMatch(gst)) {
      _snack('GST number galat hai (15 character, jaise 27AAPFU0939F1ZV)');
      return null;
    }
    return {
      'customer_name': _name.text.trim(),
      'customer_gstin': gst,
      'customer_address': _address.text.trim(),
      'note': _note.text.trim(),
    };
  }

  Future<void> _create() async {
    final body = _formBody();
    if (body == null) return;
    setState(() => _busy = true);
    try {
      final b = await Api.post('/bills/request/${widget.request['id']}', body) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _bill = b;
        _editing = false;
      });
    } on ApiException catch (e) {
      _snack(e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _saveEdit() async {
    final body = _formBody();
    if (body == null) return;
    setState(() => _busy = true);
    try {
      final b = await Api.patch('/bills/${_bill!['id']}', body) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _bill = b;
        _editing = false;
      });
    } on ApiException catch (e) {
      _snack(e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _print() async {
    setState(() => _busy = true);
    try {
      final d = await Api.post('/bills/${_bill!['id']}/print-link', {'format': _format}) as Map;
      final ok = await launchUrl(Uri.parse('${Api.baseUrl}${d['path']}'), mode: LaunchMode.externalApplication);
      if (!ok) _snack('Bill khul nahi paya');
    } on ApiException catch (e) {
      _snack(e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  List<Widget> _fields() => [
    TextField(controller: _name, decoration: const InputDecoration(labelText: 'Customer / firm ka naam', border: OutlineInputBorder())),
    const SizedBox(height: 8),
    TextField(
      controller: _gstin,
      textCapitalization: TextCapitalization.characters,
      maxLength: 15,
      decoration: const InputDecoration(labelText: 'Customer ka GST number (optional)', border: OutlineInputBorder()),
    ),
    TextField(controller: _address, decoration: const InputDecoration(labelText: 'Address (optional)', border: OutlineInputBorder())),
    const SizedBox(height: 8),
    TextField(controller: _note, decoration: const InputDecoration(labelText: 'Bill pe note (optional)', border: OutlineInputBorder())),
    const SizedBox(height: 12),
  ];

  Widget _summary(Map<String, dynamic> b) {
    final tax = b['tax'] as Map<String, dynamic>?;
    final gst = (b['customer_gstin'] as String?) ?? '';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Bill ${b['bill_no']}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
        if ((b['customer_name'] as String).isNotEmpty) Text('Customer: ${b['customer_name']}'),
        if (gst.isNotEmpty) Text('Customer GST: $gst'),
        const SizedBox(height: 4),
        if (tax != null) ...[
          Text('Taxable: ${rupees(tax['taxable'] as num)}   CGST: ${rupees(tax['cgst'] as num)}   SGST: ${rupees(tax['sgst'] as num)}'),
        ] else
          const Text('GST bina (shop ka GST number set nahi hai)', style: TextStyle(color: Colors.black54)),
        Text('Total: ${rupees(b['total'] as num)}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
      ],
    );
  }

  List<Widget> _body() {
    if (_loading) {
      return const [Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator()))];
    }
    if (_error != null) return [Padding(padding: const EdgeInsets.all(16), child: Text(_error!))];
    final b = _bill;
    if (b == null) {
      if (!widget.owner) {
        return const [
          Padding(padding: EdgeInsets.all(16), child: Text('Bill abhi nahi bana. Shop se bill maango.')),
        ];
      }
      return [
        const Text('Bill banao', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        const Text('GST number optional hai. Bina GST ke bhi bill ban jaata hai.', style: TextStyle(color: Colors.black54)),
        const SizedBox(height: 12),
        ..._fields(),
        FilledButton(
          onPressed: _busy ? null : _create,
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          child: const Text('Bill banao'),
        ),
      ];
    }
    return [
      _summary(b),
      const SizedBox(height: 16),
      if (_editing) ...[
        ..._fields(),
        FilledButton(onPressed: _busy ? null : _saveEdit, child: const Text('Details save karo')),
        TextButton(onPressed: () => setState(() => _editing = false), child: const Text('Wapas')),
      ] else ...[
        DropdownButtonFormField<String>(
          initialValue: _format,
          decoration: const InputDecoration(labelText: 'Print format', border: OutlineInputBorder()),
          items: [for (final e in billFormats.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
          onChanged: (v) => setState(() => _format = v ?? 'a4'),
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: _busy ? null : _print,
          icon: const Icon(Icons.print),
          label: const Text('Print / Dekho'),
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
        ),
        if (widget.owner)
          TextButton(onPressed: () => setState(() => _editing = true), child: const Text('Customer details badlo')),
      ],
    ];
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: _body(),
        ),
      ),
    );
  }
}