import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'give_referral_screen.dart';
import 'log_tyfcb_screen.dart';

const _statuses = ['given', 'contacted', 'in_progress', 'closed', 'lost'];

class ReferralsScreen extends StatefulWidget {
  const ReferralsScreen({super.key});

  @override
  State<ReferralsScreen> createState() => _ReferralsScreenState();
}

class _ReferralsScreenState extends State<ReferralsScreen> {
  Key _key = UniqueKey();

  void _refresh() => setState(() => _key = UniqueKey());

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Referrals'),
          bottom: const TabBar(
            labelColor: Colors.white,
            unselectedLabelColor: Colors.white70,
            indicatorColor: Colors.white,
            tabs: [Tab(text: 'Received'), Tab(text: 'Given')],
          ),
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () async {
            await Navigator.push(context, MaterialPageRoute(builder: (_) => const GiveReferralScreen()));
            _refresh();
          },
          icon: const Icon(Icons.send),
          label: const Text('Give referral'),
        ),
        body: TabBarView(key: _key, children: [
          _ReferralList(box: 'received', onChanged: _refresh),
          _ReferralList(box: 'given', onChanged: _refresh),
        ]),
      ),
    );
  }
}

class _ReferralList extends StatelessWidget {
  const _ReferralList({required this.box, required this.onChanged});
  final String box;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Loader<List>(
      load: () async => (await app.api.get('/api/referrals?box=$box')) as List,
      builder: (context, list, reload) {
        if (list.isEmpty) {
          return ListView(children: [
            EmptyState(box == 'received' ? 'No referrals received yet' : 'You have not given any referrals yet',
                icon: Icons.handshake_outlined),
          ]);
        }
        return ListView.builder(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 90),
          itemCount: list.length,
          itemBuilder: (context, i) {
            final r = Map<String, dynamic>.from(list[i] as Map);
            final received = box == 'received';
            return Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: Text(r['contact_name'].toString(), style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16))),
                    Pill(r['temperature'].toString(),
                        color: r['temperature'] == 'hot' ? Colors.red : (r['temperature'] == 'warm' ? Colors.orange : Colors.blueGrey)),
                  ]),
                  const SizedBox(height: 4),
                  Text(received ? 'From ${r['from_name']}' : 'To ${r['to_name']} (${r['to_business'] ?? ''})',
                      style: const TextStyle(color: Colors.grey)),
                  if ((r['details'] ?? '').toString().isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: Text(r['details'].toString())),
                  const SizedBox(height: 10),
                  Row(children: [
                    Pill(r['status'].toString()),
                    const SizedBox(width: 8),
                    Text(shortDate(r['created_at']), style: const TextStyle(color: Colors.grey, fontSize: 12)),
                    const Spacer(),
                    if (received && (r['contact_phone'] ?? '').toString().isNotEmpty)
                      IconButton(icon: const Icon(Icons.call), onPressed: () => openUrl(context, 'tel:${r['contact_phone']}')),
                    if (received && r['status'] != 'closed' && r['status'] != 'lost')
                      PopupMenuButton<String>(
                        tooltip: 'Update status',
                        onSelected: (s) async {
                          if (s == 'closed') {
                            await Navigator.push(context, MaterialPageRoute(builder: (_) => LogTyfcbScreen(referral: r)));
                          } else {
                            await guard(context, () => app.api.patch('/api/referrals/${r['id']}', {'status': s}));
                          }
                          onChanged();
                        },
                        itemBuilder: (_) => _statuses
                            .where((s) => s != r['status'])
                            .map((s) => PopupMenuItem(value: s, child: Text(s == 'closed' ? 'Closed – log business' : label(s))))
                            .toList(),
                        child: const Padding(padding: EdgeInsets.all(8), child: Text('Update', style: TextStyle(fontWeight: FontWeight.w600))),
                      ),
                  ]),
                ]),
              ),
            );
          },
        );
      },
    );
  }
}
