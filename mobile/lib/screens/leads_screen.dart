import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';

/// Customer enquiries that came from the public business directory.
class LeadsScreen extends StatelessWidget {
  const LeadsScreen({super.key});

  static const statuses = ['new', 'contacted', 'won', 'lost'];

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final listed = (app.user?['public_listing'] ?? 1) == 1;
    return Scaffold(
      appBar: AppBar(title: const Text('Customer enquiries')),
      body: Loader<List>(
        load: () async => (await app.api.get('/api/enquiries')) as List,
        builder: (context, items, reload) {
          return ListView(padding: const EdgeInsets.all(16), children: [
            Card(
              child: SwitchListTile(
                title: const Text('Show my business in the public directory'),
                subtitle: const Text('Customers can find you and send an enquiry. Your phone number is never shown.'),
                value: listed,
                onChanged: (v) async {
                  final r = await guard(context, () => app.api.patch('/api/me', {'public_listing': v}));
                  if (r != null && context.mounted) await guard(context, app.refreshUser);
                },
              ),
            ),
            const SizedBox(height: 8),
            if (items.isEmpty)
              const SizedBox(height: 300, child: EmptyState('No enquiries yet. They appear here when a customer contacts you from the directory.'))
            else
              for (final e in items.cast<Map>())
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [
                        Expanded(
                          child: Text('${e['name']}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                        ),
                        Pill('${e['status']}', color: e['status'] == 'new' ? Colors.blue.shade700 : null),
                      ]),
                      Text(shortDate(e['created_at']), style: const TextStyle(color: Colors.grey, fontSize: 12)),
                      if ((e['message'] ?? '').toString().isNotEmpty) ...[
                        const SizedBox(height: 8),
                        Text('${e['message']}'),
                      ],
                      const SizedBox(height: 10),
                      Row(children: [
                        OutlinedButton.icon(
                          onPressed: () => openUrl(context, 'tel:${e['phone']}'),
                          icon: const Icon(Icons.call, size: 18),
                          label: const Text('Call'),
                        ),
                        const SizedBox(width: 8),
                        OutlinedButton.icon(
                          onPressed: () => openUrl(context, waLink('${e['phone']}', 'Hi ${e['name']}, thanks for your enquiry.')),
                          icon: const Icon(Icons.chat, size: 18),
                          label: const Text('WhatsApp'),
                        ),
                        const Spacer(),
                        PopupMenuButton<String>(
                          tooltip: 'Update status',
                          icon: const Icon(Icons.more_vert),
                          onSelected: (s) async {
                            final r = await guard(context, () => app.api.patch('/api/enquiries/${e['id']}', {'status': s}));
                            if (r != null) await reload();
                          },
                          itemBuilder: (_) => [
                            for (final s in statuses) PopupMenuItem(value: s, child: Text('Mark as ${label(s).toLowerCase()}')),
                          ],
                        ),
                      ]),
                    ]),
                  ),
                ),
          ]);
        },
      ),
    );
  }
}
