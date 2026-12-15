import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'scan_screen.dart';

class MeetingsScreen extends StatefulWidget {
  const MeetingsScreen({super.key});

  @override
  State<MeetingsScreen> createState() => _MeetingsScreenState();
}

class _MeetingsScreenState extends State<MeetingsScreen> {
  Key _key = UniqueKey();

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final today = isoDate(DateTime.now());
    return Scaffold(
      appBar: AppBar(title: const Text('Meetings')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () async {
          await Navigator.push(context, MaterialPageRoute(builder: (_) => const ScanScreen()));
          setState(() => _key = UniqueKey());
        },
        icon: const Icon(Icons.qr_code_scanner),
        label: const Text('Check in'),
      ),
      body: Loader<List>(
        key: _key,
        load: () async => (await app.api.get('/api/meetings')) as List,
        builder: (context, list, _) {
          if (list.isEmpty) return ListView(children: const [EmptyState('No meetings scheduled yet', icon: Icons.event_busy)]);
          final upcoming = list.where((m) => m['meeting_date'].toString().compareTo(today) >= 0).toList().reversed.toList();
          final past = list.where((m) => m['meeting_date'].toString().compareTo(today) < 0).toList();
          return ListView(padding: const EdgeInsets.fromLTRB(12, 12, 12, 90), children: [
            if (upcoming.isNotEmpty) const _Header('Upcoming'),
            ...upcoming.map((m) => _tile(Map<String, dynamic>.from(m as Map), today)),
            if (past.isNotEmpty) const _Header('Past'),
            ...past.map((m) => _tile(Map<String, dynamic>.from(m as Map), today)),
          ]);
        },
      ),
    );
  }

  Widget _tile(Map<String, dynamic> m, String today) {
    final isToday = m['meeting_date'] == today;
    final my = m['my_status'];
    return Card(
      color: isToday ? Theme.of(context).colorScheme.primaryContainer : null,
      child: ListTile(
        leading: Icon(isToday ? Icons.today : Icons.event),
        title: Text(shortDate(m['meeting_date']) + (isToday ? ' (today)' : '')),
        subtitle: Text('Starts ${m['start_time']}'),
        trailing: my != null
            ? Pill(my.toString())
            : (m['status'] == 'cancelled' ? const Pill('cancelled', color: Colors.grey) : null),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header(this.text);
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(4, 12, 4, 6),
        child: Text(text, style: Theme.of(context).textTheme.titleMedium),
      );
}
