import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'give_referral_screen.dart';
import 'leads_screen.dart';
import 'log_one_to_one_screen.dart';
import 'log_tyfcb_screen.dart';
import 'notifications_screen.dart';
import 'payments_screen.dart';
import 'programme_screen.dart';
import 'roi_screen.dart';
import 'scan_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.onOpenTab});
  final void Function(int) onOpenTab;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  Key _key = UniqueKey();

  void _refresh() => setState(() => _key = UniqueKey());

  Future<void> _open(Widget page) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => page));
    _refresh();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final first = (app.user?['name'] ?? '').toString().split(' ').first;
    return Scaffold(
      appBar: AppBar(
        title: Text(app.brandName),
        actions: [
          IconButton(icon: const Icon(Icons.notifications_outlined), onPressed: () => _open(const NotificationsScreen())),
        ],
      ),
      body: Loader<Map>(
        key: _key,
        load: () async => (await app.api.get('/api/me/dashboard')) as Map,
        builder: (context, d, reload) {
          final s = Map<String, dynamic>.from(d['stats'] as Map);
          final next = d['next_meeting'] as Map?;
          final daysLeft = d['membership_days_left'] as int?;
          final att = s['attendance_rate'];
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text('Hello, $first', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
              Text('${app.user?['chapter'] ?? ''} · ${app.user?['category'] ?? ''}', style: const TextStyle(color: Colors.grey)),
              const SizedBox(height: 16),
              _ScoreCard(score: s['score'] as int, colour: s['score_colour'].toString()),
              const SizedBox(height: 12),
              if (((d['new_enquiries'] ?? 0) as int) > 0)
                Card(
                  color: Colors.blue.shade50,
                  child: ListTile(
                    leading: const Icon(Icons.mark_email_unread_outlined),
                    title: Text('${d['new_enquiries']} new customer enquir${d['new_enquiries'] == 1 ? 'y' : 'ies'}'),
                    subtitle: const Text('From the public business directory'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => _open(const LeadsScreen()),
                  ),
                ),
              if (app.user?['programme'] == 'udyamini' || app.user?['programme'] == 'yuva')
                Card(
                  color: programmeColor('${app.user?['programme']}').withOpacity(.08),
                  child: ListTile(
                    leading: CircleAvatar(
                        backgroundColor: programmeColor('${app.user?['programme']}'),
                        child: const Icon(Icons.star, color: Colors.white)),
                    title: Text('${programmeNames[app.user?['programme']]} programme'),
                    subtitle: const Text('Mentor, progress and results'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => _open(const ProgrammeScreen()),
                  ),
                ),
              _RoiCard(roi: Map<String, dynamic>.from((d['roi'] ?? {}) as Map), currency: app.currency, onTap: () => _open(const RoiScreen())),
              const SizedBox(height: 12),
              GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                childAspectRatio: 2.1,
                mainAxisSpacing: 10,
                crossAxisSpacing: 10,
                children: [
                  _Stat('Referrals given', '${s['referrals_given']}'),
                  _Stat('Referrals received', '${s['referrals_received']}'),
                  _Stat('Business you generated', money(s['tyfcb_generated'], app.currency)),
                  _Stat('Business you received', money(s['tyfcb_received'], app.currency)),
                  _Stat('One-to-ones', '${s['one_to_ones']}'),
                  _Stat('Attendance', att == null ? '–' : '${((att as num) * 100).round()}%'),
                ],
              ),
              const SizedBox(height: 4),
              const Text('Last 90 days', style: TextStyle(color: Colors.grey, fontSize: 12)),
              const SizedBox(height: 16),
              if (next != null)
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.event),
                    title: Text('Next meeting: ${shortDate(next['meeting_date'])}'),
                    subtitle: Text('Starts ${next['start_time']}'),
                    trailing: FilledButton.tonal(
                      onPressed: () => _open(const ScanScreen()),
                      child: const Text('Check in'),
                    ),
                  ),
                ),
              if ((daysLeft != null && daysLeft <= 30) || d['membership_expires'] == null)
                Card(
                  color: Colors.orange.shade50,
                  child: ListTile(
                    leading: const Icon(Icons.card_membership),
                    title: Text(d['membership_expires'] == null
                        ? 'Membership fee not received yet'
                        : (daysLeft! < 0 ? 'Membership expired' : 'Membership ends in $daysLeft days')),
                    trailing: FilledButton(onPressed: () => _open(const PaymentsScreen()), child: const Text('Pay')),
                  ),
                ),
              const SizedBox(height: 8),
              Text('Quick actions', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 8),
              Wrap(spacing: 10, runSpacing: 10, children: [
                _Action(Icons.send, 'Give referral', () => _open(const GiveReferralScreen())),
                _Action(Icons.currency_rupee, 'Log business closed', () => _open(const LogTyfcbScreen())),
                _Action(Icons.coffee, 'Log one-to-one', () => _open(const LogOneToOneScreen())),
                _Action(Icons.qr_code_scanner, 'Meeting check-in', () => _open(const ScanScreen())),
                _Action(Icons.people, 'Find a member', () => widget.onOpenTab(1)),
                _Action(Icons.trending_up, 'My ROI', () => _open(const RoiScreen())),
                _Action(Icons.mail_outline, 'Customer enquiries', () => _open(const LeadsScreen())),
              ]),
            ],
          );
        },
      ),
    );
  }
}

class _ScoreCard extends StatelessWidget {
  const _ScoreCard({required this.score, required this.colour});
  final int score;
  final String colour;

  @override
  Widget build(BuildContext context) {
    final c = statusColor(colour);
    final text = {'green': 'Great going', 'amber': 'Room to grow', 'red': 'Needs attention'}[colour] ?? '';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(children: [
          SizedBox(
            width: 72,
            height: 72,
            child: Stack(alignment: Alignment.center, children: [
              CircularProgressIndicator(value: score / 100, strokeWidth: 7, color: c, backgroundColor: c.withOpacity(.15)),
              Text('$score', style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: c)),
            ]),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Your member score', style: TextStyle(fontWeight: FontWeight.w600)),
              Text(text, style: TextStyle(color: c, fontWeight: FontWeight.w600)),
              const Text('Attendance, referrals, one-to-ones and closed business.', style: TextStyle(color: Colors.grey, fontSize: 12)),
            ]),
          ),
        ]),
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat(this.label, this.value);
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

class _Action extends StatelessWidget {
  const _Action(this.icon, this.label, this.onTap);
  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => ActionChip(avatar: Icon(icon, size: 18), label: Text(label), onPressed: onTap);
}

class _RoiCard extends StatelessWidget {
  const _RoiCard({required this.roi, required this.currency, required this.onTap});
  final Map<String, dynamic> roi;
  final String currency;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final multiple = roi['multiple'] as num?;
    return Card(
      child: ListTile(
        leading: const Icon(Icons.trending_up),
        title: Text(multiple == null ? 'Return on membership' : '${multiple}x return on your membership'),
        subtitle: Text('Fees ${money(roi['fees_paid'] ?? 0, currency)} · business received ${money(roi['business_received'] ?? 0, currency)}'),
        trailing: const Icon(Icons.chevron_right),
        onTap: onTap,
      ),
    );
  }
}
