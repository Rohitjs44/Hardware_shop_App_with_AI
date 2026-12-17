import 'package:flutter/material.dart';

import 'api.dart';
import 'customer_shell.dart';
import 'developer_shell.dart';
import 'home_page.dart';
import 'login_page.dart';
import 'owner_shell.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Api.load();
  runApp(const ShopApp());
}

class ShopApp extends StatelessWidget {
  const ShopApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Hardware Shop',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFFC2410C)),
        scaffoldBackgroundColor: const Color(0xFFF4F1EA),
      ),
      home: ValueListenableBuilder<String?>(
        valueListenable: Api.role,
        builder: (_, role, __) {
          if (role == null) return const LoginPage();
          if (role == 'customer') return const CustomerShell();
          if (role == 'owner') return const OwnerShell();
          if (role == 'developer') return const DeveloperShell();
          return HomePage(role: role);
        },
      ),
    );
  }
}