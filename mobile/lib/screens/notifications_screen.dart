import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';

class NotificationsScreen extends StatelessWidget {
  const NotificationsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Notifications')),
      body: Loader<List>(
        load: () async {
          final list = (await app.api.get('/api/notifications')) as List;
          await app.api.post('/api/notifications/read-all');
          return list;
        },
        builder: (context, list, _) {
          if (list.isEmpty) return ListView(children: const [EmptyState('No notifications yet', icon: Icons.notifications_none)]);
          return ListView.separated(
            itemCount: list.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, i) {
              final n = Map<String, dynamic>.from(list[i] as Map);
              final unread = n['is_read'] == 0;
              return ListTile(
                leading: Icon(unread ? Icons.circle : Icons.circle_outlined, size: 12, color: unread ? app.primary : Colors.grey),
                title: Text(n['title'].toString(), style: TextStyle(fontWeight: unread ? FontWeight.bold : FontWeight.normal)),
                subtitle: Text('${n['body'] ?? ''}\n${shortDate(n['created_at'])}'),
                isThreeLine: true,
              );
            },
          );
        },
      ),
    );
  }
}
