import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'leads_screen.dart';
import 'notifications_screen.dart';
import 'payments_screen.dart';
import 'programme_screen.dart';
import 'roi_screen.dart';

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final u = app.user ?? {};
    final name = (u['name'] ?? '').toString();
    final wa = (app.config['whatsapp_number'] ?? '').toString();
    final support = wa.isNotEmpty ? wa : (app.config['support_phone'] ?? '').toString();
    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: RefreshIndicator(
        onRefresh: () async {
          await guard(context, app.refreshUser);
        },
        child: ListView(padding: const EdgeInsets.all(16), children: [
          Row(children: [
            CircleAvatar(radius: 32, child: Text(name.isEmpty ? '?' : name[0], style: const TextStyle(fontSize: 26))),
            const SizedBox(width: 16),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(name, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold)),
                Text('${u['business_name'] ?? ''}'),
                Text('${u['category'] ?? ''} · ${u['chapter'] ?? ''}', style: const TextStyle(color: Colors.grey)),
              ]),
            ),
          ]),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const EditProfileScreen())),
            icon: const Icon(Icons.edit),
            label: const Text('Edit my profile'),
          ),
          const SizedBox(height: 16),
          Card(
            child: Column(children: [
              ListTile(
                leading: const Icon(Icons.card_membership),
                title: const Text('Membership'),
                subtitle: Text(u['membership_expires'] == null ? 'Fee not received yet' : 'Valid until ${shortDate(u['membership_expires'])}'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const PaymentsScreen())),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.star_outline),
                title: Text(u['programme'] == 'udyamini' || u['programme'] == 'yuva'
                    ? '${programmeNames[u['programme']]} programme'
                    : 'Mentoring'),
                subtitle: const Text('Mentor, progress, results and mentees'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const ProgrammeScreen())),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.trending_up),
                title: const Text('My return on membership'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const RoiScreen())),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.mail_outline),
                title: const Text('Customer enquiries'),
                subtitle: Text((u['public_listing'] ?? 1) == 1 ? 'Listed in the public directory' : 'Hidden from the public directory'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const LeadsScreen())),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.notifications_outlined),
                title: const Text('Notifications'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const NotificationsScreen())),
              ),
              if (support.isNotEmpty) ...[
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.support_agent),
                  title: const Text('Contact support'),
                  subtitle: Text(support),
                  onTap: () => openUrl(context, waLink(support, 'Hi, I need help with the ${app.brandName} app.')),
                ),
              ],
              if ((app.config['privacy_url'] ?? '').toString().isNotEmpty) ...[
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.privacy_tip_outlined),
                  title: const Text('Privacy policy'),
                  onTap: () => openUrl(context, app.config['privacy_url'].toString()),
                ),
              ],
            ]),
          ),
          const SizedBox(height: 16),
          TextButton.icon(
            onPressed: () => app.logout(),
            icon: const Icon(Icons.logout),
            label: const Text('Log out'),
          ),
        ]),
      ),
    );
  }
}

class EditProfileScreen extends StatefulWidget {
  const EditProfileScreen({super.key});

  @override
  State<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends State<EditProfileScreen> {
  late final Map<String, TextEditingController> _c;
  bool _busy = false;
  static const _fields = {
    'name': 'Full name',
    'business_name': 'Business name',
    'email': 'Email',
    'website': 'Website',
    'about': 'About your business',
    'ideal_referral': 'A good referral for me is…',
  };

  @override
  void initState() {
    super.initState();
    final u = context.read<AppState>().user ?? {};
    _c = {for (final k in _fields.keys) k: TextEditingController(text: (u[k] ?? '').toString())};
  }

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final r = await guard(context, () => app.api.patch('/api/me', {for (final e in _c.entries) e.key: e.value.text.trim()}));
    if (r != null) await guard(context, app.refreshUser);
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showMsg(context, 'Profile saved');
      Navigator.pop(context);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Edit profile')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        for (final e in _fields.entries)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: TextField(
              controller: _c[e.key],
              maxLines: e.key == 'about' || e.key == 'ideal_referral' ? 3 : 1,
              keyboardType: e.key == 'email' ? TextInputType.emailAddress : TextInputType.text,
              decoration: InputDecoration(labelText: e.value, alignLabelWithHint: true),
            ),
          ),
        const SizedBox(height: 8),
        FilledButton(
          onPressed: _busy ? null : _save,
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
          child: const Text('Save'),
        ),
      ]),
    );
  }
}
