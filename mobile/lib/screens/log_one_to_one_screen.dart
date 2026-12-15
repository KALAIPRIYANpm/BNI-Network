import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'directory_screen.dart';

class LogOneToOneScreen extends StatefulWidget {
  const LogOneToOneScreen({super.key, this.withMember});
  final Map<String, dynamic>? withMember;

  @override
  State<LogOneToOneScreen> createState() => _LogOneToOneScreenState();
}

class _LogOneToOneScreenState extends State<LogOneToOneScreen> {
  Map<String, dynamic>? _other;
  DateTime _date = DateTime.now();
  final _notes = TextEditingController();
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _other = widget.withMember;
  }

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_other == null) {
      showMsg(context, 'Pick the member you met', error: true);
      return;
    }
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final r = await guard(context, () => app.api.post('/api/one-to-ones', {
          'other_user_id': _other!['id'],
          'met_on': isoDate(_date),
          'notes': _notes.text.trim(),
        }));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showMsg(context, 'One-to-one logged');
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Log a one-to-one')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(
          child: ListTile(
            leading: const Icon(Icons.person),
            title: Text(_other == null ? 'Choose a member' : _other!['name'].toString()),
            subtitle: _other == null ? null : Text(_other!['business_name']?.toString() ?? ''),
            trailing: const Icon(Icons.arrow_drop_down),
            onTap: () async {
              final m = await pickMember(context);
              if (m != null) setState(() => _other = m);
            },
          ),
        ),
        Card(
          child: ListTile(
            leading: const Icon(Icons.calendar_today),
            title: Text(shortDate(isoDate(_date))),
            subtitle: const Text('Date you met'),
            onTap: () async {
              final d = await showDatePicker(
                context: context,
                initialDate: _date,
                firstDate: DateTime.now().subtract(const Duration(days: 90)),
                lastDate: DateTime.now(),
              );
              if (d != null) setState(() => _date = d);
            },
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _notes,
          maxLines: 3,
          decoration: const InputDecoration(labelText: 'What did you learn? (optional)', alignLabelWithHint: true),
        ),
        const SizedBox(height: 24),
        FilledButton(
          onPressed: _busy ? null : _submit,
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
          child: const Text('Save'),
        ),
      ]),
    );
  }
}
