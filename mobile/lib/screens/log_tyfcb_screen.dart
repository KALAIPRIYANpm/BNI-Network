import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'directory_screen.dart';

/// "Thank you for closed business": log the value of business you won from a member's referral.
class LogTyfcbScreen extends StatefulWidget {
  const LogTyfcbScreen({super.key, this.referral});
  final Map<String, dynamic>? referral;

  @override
  State<LogTyfcbScreen> createState() => _LogTyfcbScreenState();
}

class _LogTyfcbScreenState extends State<LogTyfcbScreen> {
  Map<String, dynamic>? _thanked;
  final _amount = TextEditingController();
  final _notes = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _amount.dispose();
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final amount = int.tryParse(_amount.text.replaceAll(',', '').trim());
    if (amount == null || amount <= 0) {
      showMsg(context, 'Enter the business value in rupees', error: true);
      return;
    }
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final body = <String, dynamic>{'amount': amount, 'notes': _notes.text.trim()};
    if (widget.referral != null) {
      body['referral_id'] = widget.referral!['id'];
    } else if (_thanked != null) {
      body['thanked_user_id'] = _thanked!['id'];
    }
    final r = await guard(context, () => app.api.post('/api/tyfcb', body));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showMsg(context, 'Thank you logged. ${money(amount, app.currency)} recorded.');
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ref = widget.referral;
    return Scaffold(
      appBar: AppBar(title: const Text('Log business closed')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        if (ref != null)
          Card(
            child: ListTile(
              leading: const Icon(Icons.handshake),
              title: Text(ref['contact_name'].toString()),
              subtitle: Text('Referral from ${ref['from_name']}'),
            ),
          )
        else ...[
          const Text('Which member referred this business? (optional)', style: TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 8),
          Card(
            child: ListTile(
              leading: const Icon(Icons.person),
              title: Text(_thanked == null ? 'Choose a member' : _thanked!['name'].toString()),
              trailing: const Icon(Icons.arrow_drop_down),
              onTap: () async {
                final m = await pickMember(context);
                if (m != null) setState(() => _thanked = m);
              },
            ),
          ),
        ],
        const SizedBox(height: 16),
        TextField(
          controller: _amount,
          keyboardType: TextInputType.number,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          decoration: InputDecoration(labelText: 'Business value', prefixText: '${context.read<AppState>().currency} '),
        ),
        const SizedBox(height: 12),
        TextField(controller: _notes, maxLines: 2, decoration: const InputDecoration(labelText: 'Notes (optional)')),
        const SizedBox(height: 24),
        FilledButton(
          onPressed: _busy ? null : _submit,
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
          child: const Text('Say thank you'),
        ),
      ]),
    );
  }
}
