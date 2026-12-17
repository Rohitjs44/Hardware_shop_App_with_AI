import 'package:flutter/material.dart';

import 'api.dart';
import 'bill_sheet.dart' show billFormats;

/// Dukaan ki details jo bill ke upar chhapti hain. GST sab optional hai.
class ShopSettingsPage extends StatefulWidget {
  const ShopSettingsPage({super.key});

  @override
  State<ShopSettingsPage> createState() => _ShopSettingsPageState();
}

class _ShopSettingsPageState extends State<ShopSettingsPage> {
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _address = TextEditingController();
  final _gstin = TextEditingController();
  final _pct = TextEditingController(text: '0');
  final _prefix = TextEditingController(text: 'HS');
  final _footer = TextEditingController();
  String _format = 'a4';
  bool _loading = true;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in [_name, _phone, _address, _gstin, _pct, _prefix, _footer]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final s = await Api.get('/bills/settings') as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _name.text = s['name'] as String;
        _phone.text = s['phone'] as String;
        _address.text = s['address'] as String;
        _gstin.text = s['gstin'] as String;
        _pct.text = '${s['gst_percent']}'.replaceAll(RegExp(r'\.0$'), '');
        _prefix.text = s['bill_prefix'] as String;
        _footer.text = s['footer'] as String;
        _format = s['default_format'] as String;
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

  void _snack(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Future<void> _save() async {
    final gst = _gstin.text.trim().toUpperCase();
    final pct = double.tryParse(_pct.text.trim()) ?? 0;
    if (gst.isNotEmpty && !RegExp(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$').hasMatch(gst)) {
      _snack('Shop ka GST number galat hai (15 character)');
      return;
    }
    if (pct > 0 && gst.isEmpty) {
      _snack('GST % lagane ke liye shop ka GST number bharna hoga');
      return;
    }
    setState(() => _busy = true);
    try {
      await Api.put('/bills/settings', {
        'name': _name.text.trim(),
        'phone': _phone.text.trim(),
        'address': _address.text.trim(),
        'gstin': gst,
        'gst_percent': pct,
        'bill_prefix': _prefix.text.trim().isEmpty ? 'HS' : _prefix.text.trim(),
        'footer': _footer.text.trim(),
        'default_format': _format,
      });
      _snack('Save ho gaya');
    } on ApiException catch (e) {
      _snack(e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  Widget _f(TextEditingController c, String label, {String? helper, int? maxLength, TextInputType? type}) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: TextField(
      controller: c,
      maxLength: maxLength,
      keyboardType: type,
      decoration: InputDecoration(labelText: label, helperText: helper, border: const OutlineInputBorder()),
    ),
  );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Shop settings / bill')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
          ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(_error!)))
          : ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text('Ye details bill ke upar chhapengi.', style: TextStyle(color: Colors.black54)),
          const SizedBox(height: 12),
          _f(_name, 'Dukaan ka naam'),
          _f(_phone, 'Phone', type: TextInputType.phone),
          _f(_address, 'Address'),
          const Text('GST (optional)', style: TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          _f(_gstin, 'Shop ka GST number', helper: 'Khali chhodo to bill bina GST ke banega', maxLength: 15),
          _f(_pct, 'GST % (0 = GST nahi)',
              helper: 'Prices GST samet maani jaati hain. Pehle apne CA se pooch lena.',
              type: const TextInputType.numberWithOptions(decimal: true)),
          const Text('Bill', style: TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          _f(_prefix, 'Bill number ka shuruaati akshar (jaise HS)', maxLength: 6),
          _f(_footer, 'Bill ke neeche ki line'),
          Padding(
            padding: const EdgeInsets.only(bottom: 16),
            child: DropdownButtonFormField<String>(
              initialValue: _format,
              decoration: const InputDecoration(
                  labelText: 'Aam taur par kaunsa print format', border: OutlineInputBorder()),
              items: [for (final e in billFormats.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
              onChanged: (v) => setState(() => _format = v ?? 'a4'),
            ),
          ),
          FilledButton(
            onPressed: _busy ? null : _save,
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
            child: const Text('Save karo'),
          ),
        ],
      ),
    );
  }
}