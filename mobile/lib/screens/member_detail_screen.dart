import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'give_referral_screen.dart';
import 'log_one_to_one_screen.dart';

class MemberDetailScreen extends StatelessWidget {
  const MemberDetailScreen({super.key, required this.memberId});
  final int memberId;

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Member')),
      body: Loader<Map>(
        load: () async => (await app.api.get('/api/members/$memberId')) as Map,
        builder: (context, raw, _) {
          final m = Map<String, dynamic>.from(raw);
          final stats = Map<String, dynamic>.from((m['stats'] ?? {}) as Map);
          final phone = (m['phone'] ?? '').toString();
          final name = (m['name'] ?? '').toString();
          return ListView(padding: const EdgeInsets.all(16), children: [
            Center(
              child: CircleAvatar(radius: 40, child: Text(name.isEmpty ? '?' : name[0], style: const TextStyle(fontSize: 32))),
            ),
            const SizedBox(height: 12),
            Text(name, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold)),
            if (m['leader_title'] != null) Center(child: Pill(m['leader_title'].toString(), color: app.primary)),
            Text('${m['business_name'] ?? ''}', textAlign: TextAlign.center),
            Text('${m['category'] ?? ''} · ${m['chapter'] ?? ''}, ${m['city'] ?? ''}',
                textAlign: TextAlign.center, style: const TextStyle(color: Colors.grey)),
            const SizedBox(height: 16),
            Row(mainAxisAlignment: MainAxisAlignment.center, children: [
              if (phone.isNotEmpty)
                OutlinedButton.icon(onPressed: () => openUrl(context, 'tel:$phone'), icon: const Icon(Icons.call), label: const Text('Call')),
              const SizedBox(width: 10),
              if (phone.isNotEmpty)
                OutlinedButton.icon(
                    onPressed: () => openUrl(context, waLink(phone, 'Hi $name, I found you on ${app.brandName}.')),
                    icon: const Icon(Icons.chat),
                    label: const Text('WhatsApp')),
            ]),
            const SizedBox(height: 16),
            Row(children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => GiveReferralScreen(toMember: m))),
                  icon: const Icon(Icons.send),
                  label: const Text('Give referral'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: FilledButton.tonalIcon(
                  onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => LogOneToOneScreen(withMember: m))),
                  icon: const Icon(Icons.coffee),
                  label: const Text('Log 1-2-1'),
                ),
              ),
            ]),
            const SizedBox(height: 20),
            if ((m['about'] ?? '').toString().isNotEmpty) _section('About', m['about'].toString()),
            if ((m['ideal_referral'] ?? '').toString().isNotEmpty) _section('A good referral for me is', m['ideal_referral'].toString()),
            if ((m['website'] ?? '').toString().isNotEmpty)
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.language),
                title: Text(m['website'].toString()),
                onTap: () {
                  final w = m['website'].toString();
                  openUrl(context, w.startsWith('http') ? w : 'https://$w');
                },
              ),
            const Divider(),
            Text('Last 90 days', style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 6),
            Text('${stats['referrals_given'] ?? 0} referrals given · ${stats['one_to_ones'] ?? 0} one-to-ones · '
                '${money(stats['tyfcb_generated'] ?? 0, app.currency)} business generated for others'),
          ]);
        },
      ),
    );
  }

  Widget _section(String title, String text) => Padding(
        padding: const EdgeInsets.only(bottom: 14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
          const SizedBox(height: 4),
          Text(text),
        ]),
      );
}
