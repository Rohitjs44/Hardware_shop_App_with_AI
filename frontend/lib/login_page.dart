import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

import 'api.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  // Online site par customer ko server address ka option nahi dikhana
  bool get _showServer => !(kIsWeb && Uri.base.host != 'localhost' && Uri.base.host != '127.0.0.1');

  final _phone = TextEditingController();
  final _pin = TextEditingController();
  final _otp = TextEditingController();
  final _name = TextEditingController();
  final _setup = TextEditingController();
  final _server = TextEditingController(text: Api.baseUrl);
  String _method = 'pin'; // 'pin' ya 'otp' (OTP se seedha login)
  String _flow = 'login'; // PIN ke andar: 'login', 'signup' ya 'reset'
  bool _verify = false; // server asli SMS se phone verify karta hai?
  bool _otpSent = false;
  bool _hide = true;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _loadConfig();
  }

  @override
  void dispose() {
    for (final c in [_phone, _pin, _otp, _name, _setup, _server]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _loadConfig() async {
    final c = await Api.config();
    if (!mounted || c == null) return;
    setState(() => _verify = c['verify_phone'] == true);
  }

  void _msg(String m) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));

  void _go(String flow) => setState(() {
    _flow = flow;
    _otpSent = false;
    _otp.clear();
  });

  Future<void> _run(Future<void> Function() job) async {
    setState(() => _busy = true);
    try {
      await Api.setBaseUrl(_server.text);
      await job();
    } on ApiException catch (e) {
      if (mounted) _msg(e.message);
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _sendOtp() => _run(() async {
    final otp = await Api.sendOtp(_phone.text.trim());
    if (!mounted) return;
    setState(() => _otpSent = true);
    if (otp != null) {
      _otp.text = otp;
      _msg('Dev mode OTP: $otp');
    } else {
      _msg('OTP SMS se bhej diya');
    }
  });

  Future<void> _verifyOtpLogin() => _run(() => Api.verifyOtp(_phone.text.trim(), _otp.text.trim(), _name.text.trim()));

  Future<void> _pinSubmit() => _run(() async {
    final phone = _phone.text.trim();
    if (_flow == 'signup') {
      await Api.register(phone, _pin.text, _name.text.trim(), _setup.text.trim(), otp: _otp.text.trim());
    } else if (_flow == 'reset') {
      await Api.resetPin(phone, _otp.text.trim(), _pin.text);
    } else {
      await Api.login(phone, _pin.text);
    }
  });

  Widget _button(String label, VoidCallback onTap) => FilledButton(
    onPressed: _busy ? null : onTap,
    style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
    child: Text(label),
  );

  Widget _otpField() => TextField(
    controller: _otp,
    keyboardType: TextInputType.number,
    maxLength: 6,
    decoration: const InputDecoration(labelText: '6 digit OTP', border: OutlineInputBorder()),
  );

  List<Widget> _pinForm() {
    final signup = _flow == 'signup';
    final reset = _flow == 'reset';
    return [
      if ((signup || reset) && _verify) ...[
        _button(_otpSent ? 'OTP dobara bhejo' : 'OTP bhejo (phone verify)', _sendOtp),
        if (_otpSent) ...[const SizedBox(height: 8), _otpField()],
        if (signup)
          const Padding(
            padding: EdgeInsets.only(bottom: 8),
            child: Text('Customer: OTP zaroori. Owner/developer: OTP ki jagah setup code.', style: TextStyle(fontSize: 12)),
          ),
        const SizedBox(height: 8),
      ],
      TextField(
        controller: _pin,
        obscureText: _hide,
        keyboardType: TextInputType.visiblePassword,
        onSubmitted: (_) => _busy ? null : _pinSubmit(),
        decoration: InputDecoration(
          labelText: reset
              ? 'Naya PIN (customer: 4-6 digit, staff: 8+ characters)'
              : signup
              ? 'Naya PIN (customer: 4-6 digit, staff: 8+ characters)'
              : 'PIN / password',
          border: const OutlineInputBorder(),
          suffixIcon: IconButton(
            icon: Icon(_hide ? Icons.visibility : Icons.visibility_off),
            onPressed: () => setState(() => _hide = !_hide),
          ),
        ),
      ),
      if (signup) ...[
        const SizedBox(height: 8),
        TextField(controller: _name, decoration: const InputDecoration(labelText: 'Naam', border: OutlineInputBorder())),
        const SizedBox(height: 8),
        TextField(
          controller: _setup,
          obscureText: true,
          decoration: const InputDecoration(labelText: 'Setup code (sirf owner/developer)', border: OutlineInputBorder()),
        ),
      ],
      const SizedBox(height: 12),
      _button(reset ? 'PIN reset karo' : signup ? 'PIN set karo' : 'Login', _pinSubmit),
      if (_flow == 'login') ...[
        TextButton(onPressed: () => _go('signup'), child: const Text('Naya account / PIN set karo')),
        if (_verify) TextButton(onPressed: () => _go('reset'), child: const Text('PIN bhool gaye?')),
      ] else
        TextButton(onPressed: () => _go('login'), child: const Text('Wapas login par')),
    ];
  }

  List<Widget> _otpLoginForm() => [
    _button('OTP bhejo', _sendOtp),
    if (_otpSent) ...[
      const SizedBox(height: 12),
      _otpField(),
      TextField(controller: _name, decoration: const InputDecoration(labelText: 'Naam (pehli baar)', border: OutlineInputBorder())),
      const SizedBox(height: 12),
      _button('Login', _verifyOtpLogin),
    ],
    const Padding(
      padding: EdgeInsets.only(top: 8),
      child: Text('Owner aur developer PIN/password se login karein.', textAlign: TextAlign.center),
    ),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Hardware Shop', style: Theme.of(context).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 16),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'pin', label: Text('PIN se')),
                      ButtonSegment(value: 'otp', label: Text('OTP se')),
                    ],
                    selected: {_method},
                    onSelectionChanged: (s) => setState(() {
                      _method = s.first;
                      _otpSent = false;
                      _otp.clear();
                    }),
                  ),
                  const SizedBox(height: 16),
                  TextField(
                    controller: _phone,
                    keyboardType: TextInputType.phone,
                    maxLength: 10,
                    decoration: const InputDecoration(labelText: '10 digit mobile number', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  ..._method == 'pin' ? _pinForm() : _otpLoginForm(),
                  const SizedBox(height: 8),
                  if (_showServer)
                    ExpansionTile(
                      title: const Text('Server address'),
                      onExpansionChanged: (open) {
                        if (!open) Api.setBaseUrl(_server.text).then((_) => _loadConfig());
                      },
                      children: [
                        Padding(
                          padding: const EdgeInsets.all(8),
                          child: TextField(
                            controller: _server,
                            decoration: const InputDecoration(
                              helperText: 'Asli phone ke liye: http://PC-ka-IP:8080',
                              border: OutlineInputBorder(),
                            ),
                          ),
                        ),
                      ],
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}