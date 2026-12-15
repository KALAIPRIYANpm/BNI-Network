import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../config.dart';
import '../util.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _phone = TextEditingController();
  final _code = TextEditingController();
  bool _codeSent = false;
  bool _busy = false;

  @override
  void dispose() {
    _phone.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_phone.text.trim().length < 10) {
      showMsg(context, 'Enter your 10-digit mobile number', error: true);
      return;
    }
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final ok = await guard(context, () async {
      final dev = await app.requestOtp(_phone.text.trim());
      if (dev != null) _code.text = dev; // development servers only
      return true;
    });
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (ok == true) _codeSent = true;
    });
  }

  Future<void> _verify() async {
    if (_code.text.trim().length != 6) {
      showMsg(context, 'Enter the 6-digit code', error: true);
      return;
    }
    setState(() => _busy = true);
    await guard(context, () => context.read<AppState>().verifyOtp(_phone.text.trim(), _code.text.trim()));
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(24, 48, 24, 24),
          children: [
            Center(
              child: app.logoUrl != null
                  ? Image.network(app.logoUrl!, height: 72, errorBuilder: (_, __, ___) => _dot(app))
                  : _dot(app),
            ),
            const SizedBox(height: 16),
            Text(app.brandName, textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
            if ((app.config['tagline'] ?? '').toString().isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(app.config['tagline'].toString(), textAlign: TextAlign.center, style: const TextStyle(color: Colors.grey)),
              ),
            if (app.startupError != null)
              Padding(
                padding: const EdgeInsets.only(top: 16),
                child: Text('Offline: ${app.startupError}', textAlign: TextAlign.center, style: TextStyle(color: Colors.red.shade700)),
              ),
            const SizedBox(height: 36),
            TextField(
              controller: _phone,
              enabled: !_codeSent,
              keyboardType: TextInputType.phone,
              maxLength: 13,
              decoration: const InputDecoration(labelText: 'Mobile number', prefixText: '+91 ', counterText: ''),
            ),
            if (_codeSent) ...[
              const SizedBox(height: 16),
              TextField(
                controller: _code,
                keyboardType: TextInputType.number,
                maxLength: 6,
                autofocus: true,
                decoration: const InputDecoration(labelText: '6-digit code from SMS', counterText: ''),
              ),
            ],
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _busy ? null : (_codeSent ? _verify : _send),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              child: _busy
                  ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : Text(_codeSent ? 'Log in' : 'Send code'),
            ),
            if (_codeSent)
              TextButton(onPressed: () => setState(() => _codeSent = false), child: const Text('Change number')),
            const SizedBox(height: 28),
            const Divider(),
            const SizedBox(height: 8),
            const Text('Not a member yet?', textAlign: TextAlign.center),
            TextButton(
              onPressed: () => openUrl(context, '${AppConfig.apiBaseUrl}/join'),
              child: const Text('Apply to join or book a visit'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _dot(AppState app) => CircleAvatar(
        radius: 36,
        backgroundColor: app.primary,
        child: Text(app.brandName.isEmpty ? 'N' : app.brandName[0],
            style: const TextStyle(fontSize: 30, color: Colors.white, fontWeight: FontWeight.bold)),
      );
}
