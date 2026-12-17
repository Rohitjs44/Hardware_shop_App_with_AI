import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'api.dart';

class _Action {
  final String id;
  final String summary;
  String state = 'pending'; // pending / done / cancelled / error
  _Action(this.id, this.summary);
}

class _Msg {
  final bool user;
  final String text;
  final bool error;
  final List<_Action> actions;
  _Msg(this.user, this.text, {this.error = false, List<_Action>? actions}) : actions = actions ?? [];
}

/// Teeno roles ke liye ek hi chat screen. Role ke hisaab se tools backend tay karta hai.
class AiChatPage extends StatefulWidget {
  final String role;
  const AiChatPage({super.key, required this.role});

  @override
  State<AiChatPage> createState() => _AiChatPageState();
}

class _AiChatPageState extends State<AiChatPage> {
  static String? _owner; // chat kis login ka hai, taaki logout ke baad purani chat kisi aur ko na dikhe
  static List<_Msg> _store = [];

  static const _hints = <String, List<String>>{
    'customer': [
      'Bathroom fitting ke liye kya chahiye?',
      'Pipes category ke products dikhao',
      'Abhi kaunse offers chal rahe hain?',
      'Meri pichli requests ka status batao',
    ],
    'owner': [
      'Stock khatam wale products dikhao',
      'Pending requests dikhao',
      'Pichle 7 din ki bikri aur top products',
      'Diwali ke liye 10% sale laga do',
      'Kaunse discounts chal rahe hain?',
    ],
    'developer': ['AI ka usage dikhao', 'AI ki errors dikhao', 'Saare users dikhao'],
  };

  final _input = TextEditingController();
  final _scroll = ScrollController();
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    if (_owner != Api.token) {
      _owner = Api.token;
      _store = [];
    }
  }

  @override
  void dispose() {
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _toBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(_scroll.position.maxScrollExtent,
            duration: const Duration(milliseconds: 200), curve: Curves.easeOut);
      }
    });
  }

  Future<void> _send([String? preset]) async {
    final text = (preset ?? _input.text).trim();
    if (text.isEmpty || _busy) return;
    _input.clear();
    _store.add(_Msg(true, text));
    setState(() => _busy = true);
    _toBottom();

    final history = [
      for (final m in _store)
        if (!m.error && m.text.isNotEmpty) {'role': m.user ? 'user' : 'assistant', 'content': m.text}
    ];
    final recent = history.length > 20 ? history.sublist(history.length - 20) : history;
    try {
      final d = await Api.post('/ai/chat', {'messages': recent}, timeout: const Duration(seconds: 90)) as Map;
      final actions = [for (final p in (d['pending'] as List)) _Action(p['id'] as String, p['summary'] as String)];
      _store.add(_Msg(false, d['reply'] as String, actions: actions));
    } on ApiException catch (e) {
      _store.add(_Msg(false, e.message, error: true));
    }
    if (!mounted) return;
    setState(() => _busy = false);
    _toBottom();
  }

  Future<void> _act(_Action a, bool confirm) async {
    try {
      await Api.post(confirm ? '/ai/confirm/${a.id}' : '/ai/cancel/${a.id}', {});
      a.state = confirm ? 'done' : 'cancelled';
      // AI ko bhi pata chale ki kaam ho gaya ya cancel hua
      _store.add(_Msg(false, confirm ? 'Ho gaya: ${a.summary}' : 'Cancel kar diya: ${a.summary}'));
    } on ApiException catch (e) {
      a.state = 'error';
      _store.add(_Msg(false, e.message, error: true));
    }
    if (!mounted) return;
    setState(() {});
    _toBottom();
  }

  Widget _empty(List<String> hints) {
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.auto_awesome, size: 40),
            const SizedBox(height: 12),
            const Text('AI Sathi', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            const Text('Hindi, Hinglish ya English mein poochho', textAlign: TextAlign.center),
            const SizedBox(height: 16),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              alignment: WrapAlignment.center,
              children: [for (final h in hints) ActionChip(label: Text(h), onPressed: () => _send(h))],
            ),
          ],
        ),
      ),
    );
  }

  Widget _actionCard(_Action a) {
    final cs = Theme.of(context).colorScheme;
    Widget bottom;
    if (a.state == 'pending') {
      bottom = Row(children: [
        FilledButton(onPressed: () => _act(a, true), child: const Text('Confirm')),
        const SizedBox(width: 8),
        OutlinedButton(onPressed: () => _act(a, false), child: const Text('Cancel')),
      ]);
    } else {
      const labels = {'done': 'Ho gaya', 'cancelled': 'Cancel kiya', 'error': 'Nahi ho paya'};
      bottom = Text(labels[a.state] ?? '', style: const TextStyle(fontWeight: FontWeight.w600));
    }
    return Container(
      margin: const EdgeInsets.only(bottom: 4),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: cs.primary),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [Text(a.summary), const SizedBox(height: 8), bottom],
      ),
    );
  }

  Widget _bubble(_Msg m) {
    final cs = Theme.of(context).colorScheme;
    final color = m.user ? cs.primary : (m.error ? const Color(0xFFF3D2D2) : Colors.white);
    final fg = m.user ? Colors.white : Colors.black87;
    final maxW = math.min(MediaQuery.of(context).size.width * 0.85, 560.0);
    return Align(
      alignment: m.user ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: maxW),
        child: Column(
          crossAxisAlignment: m.user ? CrossAxisAlignment.end : CrossAxisAlignment.start,
          children: [
            Container(
              margin: const EdgeInsets.symmetric(vertical: 4),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(14)),
              child: SelectableText(m.text, style: TextStyle(color: fg)),
            ),
            for (final a in m.actions) _actionCard(a),
          ],
        ),
      ),
    );
  }

  Widget _typing() {
    return const Padding(
      padding: EdgeInsets.all(8),
      child: Row(children: [
        SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)),
        SizedBox(width: 8),
        Text('soch raha hai...'),
      ]),
    );
  }

  @override
  Widget build(BuildContext context) {
    final hints = _hints[widget.role] ?? const <String>[];
    return Column(
      children: [
        Expanded(
          child: _store.isEmpty
              ? _empty(hints)
              : ListView.builder(
            controller: _scroll,
            padding: const EdgeInsets.all(12),
            itemCount: _store.length + (_busy ? 1 : 0),
            itemBuilder: (_, i) => i == _store.length ? _typing() : _bubble(_store[i]),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 8),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _input,
                  minLines: 1,
                  maxLines: 4,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) => _send(),
                  decoration: const InputDecoration(
                    hintText: 'AI se poochho...',
                    border: OutlineInputBorder(),
                    filled: true,
                    fillColor: Colors.white,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              IconButton.filled(onPressed: _busy ? null : _send, icon: const Icon(Icons.send)),
            ],
          ),
        ),
      ],
    );
  }
}