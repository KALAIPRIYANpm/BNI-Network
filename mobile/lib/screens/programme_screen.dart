import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';

const programmeNames = {'udyamini': 'Udyamini', 'yuva': 'Yuva'};
const resultNames = {
  'loan': 'Loan received',
  'order': 'Big order won',
  'hire': 'Hired someone',
  'business_started': 'Started my business',
  'job': 'Got a job',
  'internship': 'Internship',
  'training': 'Finished a training',
  'other': 'Other',
};

Color programmeColor(String? p) => p == 'udyamini' ? const Color(0xFFA3195B) : const Color(0xFF1958A3);

/// Udyamini (women) / Yuva (youth): mentor, progress since joining, results; mentors see their mentees.
class ProgrammeScreen extends StatelessWidget {
  const ProgrammeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('My programme')),
      body: Loader<Map>(
        load: () async => (await app.api.get('/api/me/programme')) as Map,
        builder: (context, pg, reload) {
          final programme = '${pg['programme']}';
          final mentees = List<Map>.from((pg['mentees'] ?? []) as List);
          final menteeList = [
            if (mentees.isNotEmpty) ...[
              const SizedBox(height: 20),
              Text('Members you mentor', style: Theme.of(context).textTheme.titleMedium),
              Card(
                child: Column(children: [
                  for (final m in mentees)
                    ListTile(
                      leading: CircleAvatar(child: Text('${m['name']}'.isEmpty ? '?' : '${m['name']}'[0])),
                      title: Text('${m['name']}'),
                      subtitle: Text('${m['business_name'] ?? ''} · ${programmeNames[m['programme']] ?? ''}'),
                      trailing: IconButton(
                        icon: const Icon(Icons.chat_outlined),
                        onPressed: () => openUrl(context,
                            waLink('${m['phone']}', 'Hi, shall we meet for a one-to-one this week?')),
                      ),
                    ),
                ]),
              ),
            ],
          ];
          if (programme == 'business') {
            return ListView(padding: const EdgeInsets.all(16), children: [
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('Thank you for mentoring. Meet your mentee every two weeks, pass them referrals '
                      'and help them with pricing and customers.'),
                ),
              ),
              if (mentees.isEmpty) const SizedBox(height: 300, child: EmptyState('No mentees yet')),
              ...menteeList,
            ]);
          }
          final m = Map<String, dynamic>.from((pg['metrics'] ?? {}) as Map);
          final mentor = pg['mentor'] as Map?;
          final outcomes = List<Map>.from((pg['outcomes'] ?? []) as List);
          final sc = m['sales_change'] as num?;
          final att = m['attendance_rate'] as num?;
          final color = programmeColor(programme);
          return ListView(padding: const EdgeInsets.all(16), children: [
            Card(
              color: color.withOpacity(.08),
              child: ListTile(
                leading: CircleAvatar(backgroundColor: color, child: const Icon(Icons.star, color: Colors.white)),
                title: Text('${pg['label']}', style: TextStyle(color: color, fontWeight: FontWeight.bold)),
                subtitle: Text('Since ${shortDate(pg['joined'])}${pg['sponsor'] != null ? ' · seat: ${pg['sponsor']}' : ''}'),
              ),
            ),
            const SizedBox(height: 12),
            Text('Your mentor', style: Theme.of(context).textTheme.titleMedium),
            Card(
              child: mentor == null
                  ? const ListTile(title: Text('Your chapter will assign a mentor soon.'))
                  : ListTile(
                      leading: CircleAvatar(child: Text('${mentor['name']}'[0])),
                      title: Text('${mentor['name']}'),
                      subtitle: Text('${mentor['business_name'] ?? ''}'),
                      trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                        IconButton(icon: const Icon(Icons.call), onPressed: () => openUrl(context, 'tel:${mentor['phone']}')),
                        IconButton(
                          icon: const Icon(Icons.chat_outlined),
                          onPressed: () => openUrl(context, waLink('${mentor['phone']}', 'Hi, can we plan our next one-to-one?')),
                        ),
                      ]),
                    ),
            ),
            const SizedBox(height: 12),
            Text('Your progress since joining', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            GridView.count(
              crossAxisCount: 2,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              childAspectRatio: 2.1,
              mainAxisSpacing: 10,
              crossAxisSpacing: 10,
              children: [
                _Tile(att == null ? '–' : '${(att * 100).round()}%', 'Attendance'),
                _Tile('${m['referrals_received'] ?? 0}', 'Referrals received'),
                _Tile(money(m['business_received'] ?? 0, app.currency), 'Business received'),
                _Tile(sc == null ? '–' : '${sc >= 0 ? '+' : ''}${(sc * 100).round()}%', 'Sales vs when you joined'),
              ],
            ),
            const SizedBox(height: 16),
            Row(children: [
              Expanded(child: Text('My results', style: Theme.of(context).textTheme.titleMedium)),
              FilledButton.icon(
                onPressed: () async {
                  final ok = await showModalBottomSheet<bool>(
                    context: context,
                    isScrollControlled: true,
                    builder: (_) => _ReportResultSheet(programme: programme),
                  );
                  if (ok == true) await reload();
                },
                icon: const Icon(Icons.check, size: 18),
                label: const Text('Report a result'),
              ),
            ]),
            const SizedBox(height: 6),
            if (outcomes.isEmpty)
              const EmptyState('Got a loan, a big order, hired someone or started your business? Report it here.',
                  icon: Icons.star_outline)
            else
              Card(
                child: Column(children: [
                  for (final o in outcomes)
                    ListTile(
                      leading: Icon(o['kind'] == 'loan' ? Icons.currency_rupee : Icons.check_circle_outline, color: color),
                      title: Text('${resultNames[o['kind']] ?? o['kind']}${o['amount'] != null ? ' · ${money(o['amount'], app.currency)}' : ''}'),
                      subtitle: Text('${shortDate(o['outcome_date'])}${(o['details'] ?? '').toString().isNotEmpty ? ' · ${o['details']}' : ''}'),
                      trailing: Pill(o['verified'] == 1 ? 'verified' : 'checking',
                          color: o['verified'] == 1 ? Colors.green.shade700 : Colors.orange.shade800),
                    ),
                ]),
              ),
            ...menteeList,
          ]);
        },
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile(this.value, this.label);
  final String value;
  final String label;

  @override
  Widget build(BuildContext context) => Card(
        margin: EdgeInsets.zero,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: [
            Text(value, style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.primary)),
            Text(label, style: const TextStyle(fontSize: 12, color: Colors.grey), maxLines: 1, overflow: TextOverflow.ellipsis),
          ]),
        ),
      );
}

class _ReportResultSheet extends StatefulWidget {
  const _ReportResultSheet({required this.programme});
  final String programme;

  @override
  State<_ReportResultSheet> createState() => _ReportResultSheetState();
}

class _ReportResultSheetState extends State<_ReportResultSheet> {
  String kind = 'loan';
  final amount = TextEditingController();
  final details = TextEditingController();
  bool busy = false;

  @override
  void dispose() {
    amount.dispose();
    details.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    final kinds = resultNames.entries.where((e) => widget.programme == 'yuva' || !['job', 'internship'].contains(e.key));
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(context).viewInsets.bottom + 16),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('Report a result', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          value: kind,
          decoration: const InputDecoration(labelText: 'What happened?'),
          items: [for (final e in kinds) DropdownMenuItem(value: e.key, child: Text(e.value))],
          onChanged: (v) => setState(() => kind = v ?? kind),
        ),
        TextField(
          controller: amount,
          keyboardType: TextInputType.number,
          decoration: const InputDecoration(labelText: 'Amount in ₹ (optional)'),
        ),
        TextField(controller: details, decoration: const InputDecoration(labelText: 'Details')),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: busy
              ? null
              : () async {
                  setState(() => busy = true);
                  final n = int.tryParse(amount.text.replaceAll(RegExp(r'\D'), ''));
                  final r = await guard(context, () => app.api.post('/api/me/programme/outcomes',
                      {'kind': kind, 'amount': n, 'details': details.text.trim()}));
                  if (!mounted) return;
                  setState(() => busy = false);
                  if (r != null) {
                    showMsg(context, 'Thank you! Result sent');
                    Navigator.pop(context, true);
                  }
                },
          child: const Text('Send'),
        ),
        const SizedBox(height: 6),
        const Text('Your chapter team will check it with you.', style: TextStyle(color: Colors.grey, fontSize: 13)),
      ]),
    );
  }
}
