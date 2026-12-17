import 'package:flutter/material.dart';

import 'ai_chat_page.dart';
import 'api.dart';
import 'dashboard_page.dart';
import 'developer_pages.dart';
import 'owner_requests_page.dart';

class DeveloperShell extends StatefulWidget {
  const DeveloperShell({super.key});

  @override
  State<DeveloperShell> createState() => _DeveloperShellState();
}

class _DeveloperShellState extends State<DeveloperShell> {
  int _tab = 0;
  static const _titles = ['Users', 'Audit logs', 'Requests', 'Dashboard', 'AI Sathi'];

  Widget _page() {
    switch (_tab) {
      case 0:
        return const UsersPage();
      case 1:
        return const AuditPage();
      case 2:
        return const OwnerRequestsPage(readOnly: true);
      case 3:
        return const DashboardPage();
      default:
        return const AiChatPage(role: 'developer');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          const Padding(padding: EdgeInsets.only(right: 4), child: Chip(label: Text('developer'))),
          IconButton(icon: const Icon(Icons.logout), tooltip: 'Logout', onPressed: Api.logout),
        ],
      ),
      body: _page(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.group_outlined), label: 'Users'),
          NavigationDestination(icon: Icon(Icons.history), label: 'Audit logs'),
          NavigationDestination(icon: Icon(Icons.inbox_outlined), label: 'Requests'),
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), label: 'Dashboard'),
          NavigationDestination(icon: Icon(Icons.auto_awesome_outlined), label: 'AI Sathi'),
        ],
      ),
    );
  }
}