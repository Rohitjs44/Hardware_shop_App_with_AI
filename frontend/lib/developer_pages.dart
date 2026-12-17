import 'dart:convert';

import 'package:flutter/material.dart';

import 'api.dart';

class UsersPage extends StatefulWidget {
  const UsersPage({super.key});

  @override
  State<UsersPage> createState() => _UsersPageState();
}

class _UsersPageState extends State<UsersPage> {
  List<dynamic>? _users;
  int? _meId;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final r = await Future.wait([Api.get('/admin/users'), Api.get('/auth/me')]);
      if (!mounted) return;
      setState(() {
        _users = r[0] as List;
        _meId = (r[1] as Map)['id'] as int;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    }
  }

  Future<void> _changeRole(Map<String, dynamic> u, String role) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Role badalna hai?'),
        content: Text('${u['name'] ?? ''} ${u['phone']}\n${u['role']} se $role'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Wapas')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Haan, badlo')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await Api.patch('/admin/users/${u['id']}/role', {'role': role});
      await _load();
    } on ApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_error != null && _users == null) {
      return Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!),
          const SizedBox(height: 12),
          FilledButton(onPressed: _load, child: const Text('Dobara try karo')),
        ]),
      );
    }
    if (_users == null) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: _users!.length,
        itemBuilder: (_, i) {
          final u = _users![i] as Map<String, dynamic>;
          final isMe = u['id'] == _meId;
          final name = (u['name'] as String?) ?? '';
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              leading: CircleAvatar(child: Text('${u['id']}')),
              title: Text(name.isEmpty ? '${u['phone']}' : name),
              subtitle: Text(isMe ? '${u['phone']} · aap' : '${u['phone']}'),
              trailing: u['role'] == 'developer'
                  ? const Chip(label: Text('developer (fixed)'))
                  : DropdownButton<String>(
                value: u['role'] as String,
                underline: const SizedBox.shrink(),
                items: const [
                  DropdownMenuItem(value: 'customer', child: Text('customer')),
                  DropdownMenuItem(value: 'owner', child: Text('owner')),
                ],
                onChanged: (v) {
                  if (v != null && v != u['role']) _changeRole(u, v);
                },
              ),
            ),
          );
        },
      ),
    );
  }
}

class AuditPage extends StatefulWidget {
  const AuditPage({super.key});

  @override
  State<AuditPage> createState() => _AuditPageState();
}

class _AuditPageState extends State<AuditPage> {
  List<dynamic>? _logs;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final d = (await Api.get('/admin/audit-logs?limit=100')) as List;
      if (!mounted) return;
      setState(() {
        _logs = d;
        _error = null;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = e.message);
    }
  }

  String _fmt(dynamic at) {
    final d = DateTime.tryParse('$at')?.toLocal();
    if (d == null) return '';
    String t(int n) => n.toString().padLeft(2, '0');
    return '${t(d.day)}/${t(d.month)} ${t(d.hour)}:${t(d.minute)}';
  }

  @override
  Widget build(BuildContext context) {
    if (_error != null && _logs == null) {
      return Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!),
          const SizedBox(height: 12),
          FilledButton(onPressed: _load, child: const Text('Dobara try karo')),
        ]),
      );
    }
    if (_logs == null) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(
      onRefresh: _load,
      child: _logs!.isEmpty
          ? ListView(children: const [SizedBox(height: 160), Center(child: Text('Abhi koi log nahi'))])
          : ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: _logs!.length,
        itemBuilder: (_, i) {
          final l = _logs![i] as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              title: Text('${l['action']} · ${l['entity']} #${l['entity_id']}',
                  style: const TextStyle(fontWeight: FontWeight.w600)),
              subtitle: Text('User ${l['user_id']} · ${_fmt(l['at'])}\n${jsonEncode(l['detail'])}'),
              isThreeLine: true,
            ),
          );
        },
      ),
    );
  }
}