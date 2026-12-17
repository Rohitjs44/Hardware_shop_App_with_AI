import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';

/// Excel / CSV se products ek saath. Excel mein list select karke Copy karo, yahan Paste karo.
class ImportPage extends StatefulWidget {
  const ImportPage({super.key});

  @override
  State<ImportPage> createState() => _ImportPageState();
}

class _ImportPageState extends State<ImportPage> {
  final _text = TextEditingController();
  bool _update = true;
  bool _busy = false;
  bool _done = false;
  Map<String, dynamic>? _report;
  String? _error;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  void _snack(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Future<void> _paste() async {
    final d = await Clipboard.getData('text/plain');
    final t = d?.text ?? '';
    if (t.trim().isEmpty) {
      _snack('Clipboard khali hai. Pehle Excel mein list Copy karo.');
      return;
    }
    if (!mounted) return;
    setState(() {
      _text.text = t;
      _report = null;
      _done = false;
      _error = null;
    });
  }

  Future<void> _copySample() async {
    try {
      final t = await Api.get('/imports/products/template') as Map;
      await Clipboard.setData(ClipboardData(text: t['csv'] as String));
      _snack('Sample copy ho gaya. Excel mein paste karke apne products bharo.');
    } on ApiException catch (e) {
      _snack(e.message);
    }
  }

  Future<void> _run(bool dry) async {
    if (_text.text.trim().isEmpty) {
      _snack('Pehle products ki list paste karo');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await Api.post('/imports/products',
          {'csv': _text.text, 'dry_run': dry, 'update_existing': _update},
          timeout: const Duration(seconds: 90)) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _report = r;
        _done = !dry;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  Widget _chip(String label, Object value, Color color) =>
      Chip(label: Text('$label: $value'), backgroundColor: color, visualDensity: VisualDensity.compact);

  Widget _reportCard(Map<String, dynamic> r) {
    final errors = (r['errors'] as List).cast<Map<String, dynamic>>();
    final preview = (r['preview'] as List).cast<Map<String, dynamic>>();
    final ok = (r['created'] as int) + (r['updated'] as int);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(_done ? 'Import ho gaya' : 'Preview (abhi kuch save nahi hua)',
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Wrap(spacing: 8, runSpacing: 4, children: [
              _chip('Kul lines', r['total'], const Color(0xFFE4DFD2)),
              _chip('Naye', r['created'], const Color(0xFFCDE8C8)),
              _chip('Update', r['updated'], const Color(0xFFCFEFE6)),
              _chip('Galat / chhoote', r['skipped'], errors.isEmpty ? const Color(0xFFE4DFD2) : const Color(0xFFF3D2D2)),
            ]),
            if (preview.isNotEmpty) ...[
              const SizedBox(height: 10),
              const Text('Shuruaati products:', style: TextStyle(fontWeight: FontWeight.w600)),
              for (final p in preview)
                Text('${p['action']}: ${p['name']} ${p['brand']} · ${p['category']} · ₹${p['price']}',
                    style: const TextStyle(fontSize: 13, color: Colors.black54)),
            ],
            if (errors.isNotEmpty) ...[
              const SizedBox(height: 10),
              const Text('Ye lines theek karni hain:', style: TextStyle(fontWeight: FontWeight.w600, color: Colors.red)),
              for (final e in errors.take(30)) Text('Line ${e['row']}: ${e['message']}', style: const TextStyle(fontSize: 13)),
              if (errors.length > 30) Text('... aur ${errors.length - 30} lines'),
            ],
            if (!_done && ok > 0) ...[
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: _busy ? null : () => _run(false),
                icon: const Icon(Icons.upload),
                label: Text('Import karo ($ok products)'),
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
              ),
              if (errors.isNotEmpty)
                const Padding(
                  padding: EdgeInsets.only(top: 4),
                  child: Text('Galat lines chhod di jaayengi, baaki import ho jaayengi.', style: TextStyle(fontSize: 12)),
                ),
            ],
            if (_done) ...[
              const SizedBox(height: 12),
              FilledButton(
                onPressed: () => Navigator.pop(context),
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                child: const Text('Products dekho'),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Products import (Excel / CSV)')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Card(
            child: Padding(
              padding: EdgeInsets.all(14),
              child: Text(
                '1. Excel mein products ki list banao. Pehli line (header) mein columns ke naam hon:\n'
                    '    name, category, price   (zaroori)\n'
                    '    brand, size, unit, stock, low_stock_limit, description   (optional)\n'
                    '2. Poori list (header ke saath) select karke Copy karo.\n'
                    '3. Neeche "Clipboard se paste karo" dabao, phir "Check karo".\n\n'
                    'Category wahi honi chahiye jo app mein hain (Hardware, Electrical, Pipes, Sanitary). '
                    'Unit: piece, meter, kg, box ya coil. Pehle se jo product hai (naam + brand + size same) uska price aur stock update ho jaata hai.',
                style: TextStyle(fontSize: 13),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(child: OutlinedButton.icon(onPressed: _copySample, icon: const Icon(Icons.copy), label: const Text('Sample copy karo'))),
            const SizedBox(width: 8),
            Expanded(child: FilledButton.icon(onPressed: _paste, icon: const Icon(Icons.paste), label: const Text('Clipboard se paste karo'))),
          ]),
          const SizedBox(height: 8),
          TextField(
            controller: _text,
            minLines: 6,
            maxLines: 12,
            onChanged: (_) => setState(() {
              _report = null;
              _done = false;
            }),
            decoration: const InputDecoration(
              hintText: 'Yahan products ki list aayegi...',
              border: OutlineInputBorder(),
              filled: true,
              fillColor: Colors.white,
            ),
          ),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: _update,
            onChanged: (v) => setState(() {
              _update = v;
              _report = null;
            }),
            title: const Text('Purane products update karo'),
            subtitle: const Text('Band karoge to jo product pehle se hai wo chhoot jaayega'),
          ),
          FilledButton(
            onPressed: _busy ? null : () => _run(true),
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
            child: _busy ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Check karo (preview)'),
          ),
          if (_error != null)
            Padding(padding: const EdgeInsets.only(top: 12), child: Text(_error!, style: const TextStyle(color: Colors.red))),
          if (_report != null) Padding(padding: const EdgeInsets.only(top: 12), child: _reportCard(_report!)),
        ],
      ),
    );
  }
}