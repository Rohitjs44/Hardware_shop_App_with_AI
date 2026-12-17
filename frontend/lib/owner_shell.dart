import 'dart:async';

import 'package:flutter/material.dart';

import 'ai_chat_page.dart';
import 'api.dart';
import 'dashboard_page.dart';
import 'discounts_page.dart';
import 'import_page.dart';
import 'owner_products_page.dart';
import 'owner_requests_page.dart';
import 'shop_settings_page.dart';

class OwnerShell extends StatefulWidget {
  const OwnerShell({super.key});

  @override
  State<OwnerShell> createState() => _OwnerShellState();
}

class _OwnerShellState extends State<OwnerShell> {
  int _tab = 0;
  int _pending = 0;
  bool _first = true;
  int _prodVersion = 0; // import ke baad Products list dobara load karne ke liye
  Timer? _timer;
  static const _titles = ['Dashboard', 'Requests', 'Products', 'AI Sathi'];

  @override
  void initState() {
    super.initState();
    _poll();
    _timer = Timer.periodic(const Duration(seconds: 20), (_) => _poll());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  /// Har 20 second mein pending requests ginta hai. Badhi ho to alert dikhata hai.
  Future<void> _poll() async {
    try {
      final d = await Api.get('/requests/pending-count') as Map;
      final n = d['pending'] as int;
      if (!mounted) return;
      final increased = !_first && n > _pending;
      setState(() {
        _pending = n;
        _first = false;
      });
      if (increased) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Nayi request aayi! ($n pending)'),
          action: SnackBarAction(label: 'Dekho', onPressed: () => setState(() => _tab = 1)),
        ));
      }
    } on ApiException catch (_) {}
  }

  Widget _page() {
    switch (_tab) {
      case 0:
        return const DashboardPage(canEdit: true);
      case 1:
        return OwnerRequestsPage(onChanged: _poll);
      case 2:
        return OwnerProductsPage(key: ValueKey(_prodVersion));
      default:
        return const AiChatPage(role: 'owner');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          const Padding(padding: EdgeInsets.only(right: 4), child: Chip(label: Text('owner'))),
          if (_tab == 2)
            IconButton(
              icon: const Icon(Icons.upload_file),
              tooltip: 'Products import (Excel / CSV)',
              onPressed: () async {
                await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ImportPage()));
                if (mounted) setState(() => _prodVersion++);
              },
            ),
          IconButton(
            icon: const Icon(Icons.local_offer_outlined),
            tooltip: 'Discounts',
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const DiscountsPage())),
          ),
          IconButton(
            icon: const Icon(Icons.settings_outlined),
            tooltip: 'Shop settings / bill',
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ShopSettingsPage())),
          ),
          IconButton(icon: const Icon(Icons.logout), tooltip: 'Logout', onPressed: Api.logout),
        ],
      ),
      body: _page(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) {
          setState(() => _tab = i);
          _poll();
        },
        destinations: [
          const NavigationDestination(icon: Icon(Icons.dashboard_outlined), label: 'Dashboard'),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: _pending > 0,
              label: Text('$_pending'),
              child: const Icon(Icons.inbox_outlined),
            ),
            label: 'Requests',
          ),
          const NavigationDestination(icon: Icon(Icons.inventory_2_outlined), label: 'Products'),
          const NavigationDestination(icon: Icon(Icons.auto_awesome_outlined), label: 'AI Sathi'),
        ],
      ),
    );
  }
}