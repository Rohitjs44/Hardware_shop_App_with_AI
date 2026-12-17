import 'package:flutter/material.dart';

import 'ai_chat_page.dart';
import 'api.dart';
import 'cart.dart';
import 'products_page.dart';
import 'requests_page.dart';

class CustomerShell extends StatefulWidget {
  const CustomerShell({super.key});

  @override
  State<CustomerShell> createState() => _CustomerShellState();
}

class _CustomerShellState extends State<CustomerShell> {
  int _tab = 0;
  static const _titles = ['Products', 'Meri Requests', 'AI Sathi'];

  Widget _page() {
    switch (_tab) {
      case 0:
        return ProductsPage(onSent: () => setState(() => _tab = 1));
      case 1:
        return const MyRequestsPage();
      default:
        return const AiChatPage(role: 'customer');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          IconButton(
            icon: const Icon(Icons.logout),
            tooltip: 'Logout',
            onPressed: () {
              Cart.instance.clear();
              Api.logout();
            },
          ),
        ],
      ),
      body: _page(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.storefront_outlined), label: 'Products'),
          NavigationDestination(icon: Icon(Icons.receipt_long_outlined), label: 'Meri Requests'),
          NavigationDestination(icon: Icon(Icons.auto_awesome_outlined), label: 'AI Sathi'),
        ],
      ),
    );
  }
}