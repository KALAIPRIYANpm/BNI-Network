import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';

/// "Is my membership paying off?" — fees paid against business received.
class RoiScreen extends StatelessWidget {
  const RoiScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('My return on membership')),
      body: Loader<Map>(
        load: () async => (await app.api.get('/api/me/roi')) as Map,
        builder: (context, d, reload) {
          final fees = (d['fees_paid'] ?? 0) as num;
          final received = (d['business_received'] ?? 0) as num;
          final multiple = d['multiple'] as num?;
          final byMonth = List<Map>.from((d['by_month'] ?? []) as List);
          final givers = List<Map>.from((d['top_givers'] ?? []) as List);
          final maxMonth = byMonth.fold<num>(0, (m, r) => (r['amount'] as num) > m ? r['amount'] as num : m);
          final primary = Theme.of(context).colorScheme.primary;

          return ListView(padding: const EdgeInsets.all(16), children: [
            Card(
              color: primary,
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(
                    multiple == null ? 'No fees recorded yet' : '${multiple}x return',
                    style: const TextStyle(color: Colors.white, fontSize: 30, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'You paid ${money(fees, app.currency)} in fees and received ${money(received, app.currency)} of business.',
                    style: const TextStyle(color: Colors.white70),
                  ),
                  const SizedBox(height: 4),
                  Text('Member since ${shortDate(d['member_since'])}', style: const TextStyle(color: Colors.white54, fontSize: 12)),
                ]),
              ),
            ),
            const SizedBox(height: 12),
            GridView.count(
              crossAxisCount: 2,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              childAspectRatio: 2.1,
              mainAxisSpacing: 10,
              crossAxisSpacing: 10,
              children: [
                _Tile('Deals closed', '${d['deals_closed'] ?? 0}'),
                _Tile('Business you gave others', money(d['business_generated'], app.currency)),
                _Tile('Referrals received', '${d['referrals_received'] ?? 0}'),
                _Tile('Referrals given', '${d['referrals_given'] ?? 0}'),
                _Tile('Directory enquiries', '${d['enquiries'] ?? 0}'),
                _Tile('Enquiries won', '${d['enquiries_won'] ?? 0}'),
              ],
            ),
            const SizedBox(height: 20),
            Text('Business received by month', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            if (byMonth.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 12),
                child: Text('Log closed business to see it here.', style: TextStyle(color: Colors.grey)),
              )
            else
              for (final r in byMonth.reversed)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Row(children: [
                    SizedBox(width: 64, child: Text('${r['month']}', style: const TextStyle(fontSize: 12))),
                    Expanded(
                      child: LayoutBuilder(
                        builder: (context, c) => Align(
                          alignment: Alignment.centerLeft,
                          child: Container(
                            height: 16,
                            width: maxMonth == 0 ? 0 : c.maxWidth * ((r['amount'] as num) / maxMonth),
                            decoration: BoxDecoration(color: primary, borderRadius: BorderRadius.circular(4)),
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    SizedBox(
                      width: 90,
                      child: Text(money(r['amount'], app.currency), textAlign: TextAlign.right, style: const TextStyle(fontSize: 12)),
                    ),
                  ]),
                ),
            const SizedBox(height: 20),
            Text('Members who sent you the most business', style: Theme.of(context).textTheme.titleMedium),
            if (givers.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 12),
                child: Text('Nobody yet.', style: TextStyle(color: Colors.grey)),
              )
            else
              Card(
                child: Column(children: [
                  for (final g in givers)
                    ListTile(
                      leading: CircleAvatar(child: Text('${g['name']}'.isEmpty ? '?' : '${g['name']}'[0])),
                      title: Text('${g['name']}'),
                      trailing: Text(money(g['amount'], app.currency), style: const TextStyle(fontWeight: FontWeight.bold)),
                    ),
                ]),
              ),
          ]);
        },
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile(this.label, this.value);
  final String label;
  final String value;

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
