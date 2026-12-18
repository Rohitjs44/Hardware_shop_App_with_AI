import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ApiException implements Exception {
  final String message;
  final int? status; // HTTP code (jaise 404)
  ApiException(this.message, [this.status]);
  @override
  String toString() => message;
}

/// Backend se baat karne wala ek hi jagah. Saari screens isi ko use karengi.
class Api {
  static String baseUrl = _defaultUrl();
  static String? token;
  static final ValueNotifier<String?> role = ValueNotifier(null);

  static String _defaultUrl() {
    if (kIsWeb) {
      final host = Uri.base.host;

      if (host == 'localhost' || host == '127.0.0.1') {
        return 'http://localhost:8080';
      }

      return 'https://hardware-shop-app-with-ai.onrender.com';
    }

    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'https://hardware-shop-app-with-ai.onrender.com';
    }
    return 'http://localhost:8080';
  }

  static Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    baseUrl = p.getString('baseUrl') ?? baseUrl;
    token = p.getString('token');
    role.value = token == null ? null : p.getString('role');
  }

  static Future<void> setBaseUrl(String url) async {
    var u = url.trim();
    while (u.endsWith('/')) {
      u = u.substring(0, u.length - 1);
    }
    if (u.isEmpty) return;
    baseUrl = u;
    final p = await SharedPreferences.getInstance();
    await p.setString('baseUrl', baseUrl);
  }

  static Future<void> logout() async {
    final p = await SharedPreferences.getInstance();
    await p.remove('token');
    await p.remove('role');
    token = null;
    role.value = null;
  }

  static Future<dynamic> get(String path) => _call('GET', path);
  static Future<dynamic> post(
    String path,
    Map<String, dynamic> body, {
    Duration? timeout,
  }) => _call('POST', path, body, timeout);
  static Future<dynamic> patch(String path, [Map<String, dynamic>? body]) =>
      _call('PATCH', path, body);
  static Future<dynamic> put(String path, Map<String, dynamic> body) =>
      _call('PUT', path, body);
  static Future<dynamic> delete(String path) => _call('DELETE', path);

  static Future<dynamic> _call(
    String method,
    String path, [
    Map<String, dynamic>? body,
    Duration? timeout,
  ]) async {
    final req = http.Request(method, Uri.parse('$baseUrl$path'));
    req.headers['Content-Type'] = 'application/json';
    if (token != null) req.headers['Authorization'] = 'Bearer $token';
    if (body != null) req.body = jsonEncode(body);

    http.Response r;
    try {
      r = await http.Response.fromStream(
        await req.send().timeout(timeout ?? const Duration(seconds: 15)),
      );
    } on TimeoutException {
      throw ApiException(
        'Server ne time par jawab nahi diya. Thodi der baad dobara try karo.',
      );
    } catch (_) {
      throw ApiException(
        'Server se connect nahi ho paya. Check karo ki server chalu hai aur server address sahi hai.',
      );
    }
    if (r.statusCode == 401 && token != null) {
      await logout();
      throw ApiException('Dobara login karo');
    }
    dynamic data;
    if (r.body.isNotEmpty) {
      try {
        data = jsonDecode(utf8.decode(r.bodyBytes));
      } catch (_) {}
    }
    if (r.statusCode >= 400) {
      final d = data is Map ? data['detail'] : null;
      throw ApiException(
        d is String ? d : 'Input galat hai (${r.statusCode})',
        r.statusCode,
      );
    }
    return data;
  }

  static Future<void> login(String phone, String pin) =>
      _auth('/auth/login', {'phone': phone, 'pin': pin});

  static Future<void> register(
    String phone,
    String pin,
    String name,
    String setupCode, {
    String otp = '',
  }) => _auth('/auth/register', {
    'phone': phone,
    'pin': pin,
    'name': name,
    'setup_code': setupCode,
    'otp': otp,
  });

  static Future<void> resetPin(String phone, String otp, String newPin) =>
      _auth('/auth/reset-pin', {'phone': phone, 'otp': otp, 'new_pin': newPin});

  /// Server ki settings (jaise: phone OTP se verify hota hai ya nahi). Na mile to null.
  static Future<Map?> config() async {
    try {
      final d = await get('/auth/config');
      return d is Map ? d : null;
    } on ApiException {
      return null;
    }
  }

  /// Demo mode mein server OTP wapas bhejta hai (screen pe dikhane ke liye), asli SMS mein null.
  static Future<String?> sendOtp(String phone) async {
    final d = await post('/auth/send-otp', {'phone': phone});
    return d is Map ? d['otp'] as String? : null;
  }

  static Future<void> verifyOtp(String phone, String otp, String name) =>
      _auth('/auth/verify-otp', {'phone': phone, 'otp': otp, 'name': name});

  static Future<void> _auth(String path, Map<String, dynamic> body) async {
    final d = await post(path, body);
    final p = await SharedPreferences.getInstance();
    token = d['access_token'] as String;
    await p.setString('token', token!);
    await p.setString('role', d['role'] as String);
    role.value =
        d['role'] as String; // ye last mein, taaki UI naye token ke saath badle
  }
}
