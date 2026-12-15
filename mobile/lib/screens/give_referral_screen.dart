import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'directory_screen.dart';

class GiveReferralScreen extends StatefulWidget {
  const GiveReferralScreen({super.key, this.toMember});
  final Map<String, dynamic>? toMember;

  @override
  State<GiveReferralScreen> createState() => _GiveReferralScreenState();
}

class _GiveReferralScreenState extends State<GiveReferralScreen> {
  Map<String, dynamic>? _to;
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _details = TextEditingController();
  String _temp = 'warm';
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _to = widget.toMember;
  }

  @override
  void dispose() {
    _name.dispose();
    _phone.dispose();
    _details.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_to == null || _name.text.trim().isEmpty) {
      showMsg(context, 'Pick a member and enter the contact name', error: true);
      return;
    }
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final r = await guard(context, () => app.api.post('/api/referrals', {
          'to_user': _to!['id'],
          'contact_name': _name.text.trim(),
          'contact_phone': _phone.text.trim(),
          'details': _details.text.trim(),
          'temperature': _temp,
        }));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showMsg(context, 'Referral sent to ${_to!['name']}');
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Give a referral')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        const Text('Who is this referral for?', style: TextStyle(fontWeight: FontWeight.w600)),
        const SizedBox(height: 8),
        Card(
          child: ListTile(
            leading: const Icon(Icons.person),
            title: Text(_to == null ? 'Choose a member' : _to!['name'].toString()),
            subtitle: _to == null ? null : Text('${_to!['category'] ?? ''} · ${_to!['business_name'] ?? ''}'),
            trailing: const Icon(Icons.arrow_drop_down),
            onTap: () async {
              final m = await pickMember(context);
              if (m != null) setState(() => _to = m);
            },
          ),
        ),
        const SizedBox(height: 16),
        TextField(controller: _name, decoration: const InputDecoration(labelText: 'Contact name (person or company)')),
        const SizedBox(height: 12),
        TextField(controller: _phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Contact phone')),
        const SizedBox(height: 12),
        TextField(
          controller: _details,
          maxLines: 3,
          decoration: const InputDecoration(labelText: 'What do they need?', alignLabelWithHint: true),
        ),
        const SizedBox(height: 16),
        const Text('How ready are they?', style: TextStyle(fontWeight: FontWeight.w600)),
        const SizedBox(height: 8),
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(value: 'hot', label: Text('Hot'), icon: Icon(Icons.local_fire_department)),
            ButtonSegment(value: 'warm', label: Text('Warm')),
            ButtonSegment(value: 'cold', label: Text('Cold')),
          ],
          selected: {_temp},
          onSelectionChanged: (s) => setState(() => _temp = s.first),
        ),
        const SizedBox(height: 24),
        FilledButton(
          onPressed: _busy ? null : _submit,
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
          child: Text(_busy ? 'Sending…' : 'Send referral'),
        ),
      ]),
    );
  }
}
