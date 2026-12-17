import 'package:flutter/material.dart';

import 'api.dart';

/// Abhi sirf connection ka saboot: /auth/me aur /products backend se aate hain.
/// Agle steps mein har role ki asli screens yahin jodenge.
class HomePage extends StatefulWidget {
  final String role;
  const HomePage({super.key, required this.role});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  late Future<List<dynamic>> _data;

  static const _next = {
    'customer': 'Products, cart aur Meri Requests',
    'owner': 'Requests, Products, Low stock',
    'developer': 'Users, Audit logs, Requests',
  };

  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() {
    _data = Future.wait([Api.get('/auth/me'), Api.get('/products?limit=100')]);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Hardware Shop'),
        actions: [
          Padding(padding: const EdgeInsets.only(right: 4), child: Chip(label: Text(widget.role))),
          IconButton(icon: const Icon(Icons.logout), tooltip: 'Logout', onPressed: Api.logout),
        ],
      ),
      body: FutureBuilder<List<dynamic>>(
        future: _data,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Text('${snap.error}', textAlign: TextAlign.center),
                  const SizedBox(height: 12),
                  FilledButton(onPressed: () => setState(_load), child: const Text('Dobara try karo')),
                ]),
              ),
            );
          }
          final me = snap.data![0] as Map;
          final products = snap.data![1] as List;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Card(
                child: ListTile(
                  leading: const Icon(Icons.check_circle, color: Colors.green),
                  title: Text('Server se connect ho gaya'),
                  subtitle: Text('${me['name'] ?? ''} ${me['phone']} · role: ${me['role']}\nProducts: ${products.length}'),
                  isThreeLine: true,
                ),
              ),
              Card(
                child: ListTile(
                  leading: const Icon(Icons.construction),
                  title: const Text('Agle step mein aayega'),
                  subtitle: Text(_next[widget.role] ?? ''),
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}
