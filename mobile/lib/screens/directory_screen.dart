import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';
import 'member_detail_screen.dart';

class DirectoryScreen extends StatefulWidget {
  const DirectoryScreen({super.key});

  @override
  State<DirectoryScreen> createState() => _DirectoryScreenState();
}

class _DirectoryScreenState extends State<DirectoryScreen> {
  String _q = '';
  String _scope = 'chapter';
  Timer? _debounce;
  Key _key = UniqueKey();

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }

  void _search(String v) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), () => setState(() {
          _q = v.trim();
          _key = UniqueKey();
        }));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Members')),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          child: TextField(
            onChanged: _search,
            decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name, business, category or city'),
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
          child: SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'chapter', label: Text('My chapter')),
              ButtonSegment(value: 'all', label: Text('Whole network')),
            ],
            selected: {_scope},
            onSelectionChanged: (s) => setState(() {
              _scope = s.first;
              _key = UniqueKey();
            }),
          ),
        ),
        Expanded(
          child: Loader<List>(
            key: _key,
            load: () async => (await app.api.get('/api/members?scope=$_scope&q=${Uri.encodeQueryComponent(_q)}')) as List,
            builder: (context, list, reload) {
              final me = app.user?['id'];
              final others = list.where((m) => m['id'] != me).toList();
              if (others.isEmpty) {
                return ListView(children: const [EmptyState('No members found', icon: Icons.person_search)]);
              }
              return ListView.separated(
                itemCount: others.length,
                separatorBuilder: (_, __) => const Divider(height: 1),
                itemBuilder: (context, i) => MemberTile(
                  member: Map<String, dynamic>.from(others[i] as Map),
                  onTap: () => Navigator.push(context,
                      MaterialPageRoute(builder: (_) => MemberDetailScreen(memberId: others[i]['id'] as int))),
                ),
              );
            },
          ),
        ),
      ]),
    );
  }
}

class MemberTile extends StatelessWidget {
  const MemberTile({super.key, required this.member, this.onTap});
  final Map<String, dynamic> member;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final name = (member['name'] ?? '').toString();
    final photo = (member['photo_url'] ?? '').toString();
    return ListTile(
      onTap: onTap,
      leading: CircleAvatar(
        backgroundImage: photo.startsWith('http') ? NetworkImage(photo) : null,
        child: photo.startsWith('http') ? null : Text(name.isEmpty ? '?' : name[0]),
      ),
      title: Text(name, style: const TextStyle(fontWeight: FontWeight.w600)),
      subtitle: Text('${member['category'] ?? ''}\n${member['business_name'] ?? ''} · ${member['chapter'] ?? ''}'),
      isThreeLine: true,
      trailing: const Icon(Icons.chevron_right),
    );
  }
}

/// Bottom sheet to pick another member (used by referral, TYFCB and one-to-one forms).
Future<Map<String, dynamic>?> pickMember(BuildContext context) {
  return showModalBottomSheet<Map<String, dynamic>>(
    context: context,
    isScrollControlled: true,
    builder: (_) => const FractionallySizedBox(heightFactor: .85, child: _MemberPicker()),
  );
}

class _MemberPicker extends StatefulWidget {
  const _MemberPicker();

  @override
  State<_MemberPicker> createState() => _MemberPickerState();
}

class _MemberPickerState extends State<_MemberPicker> {
  String _q = '';
  Key _key = UniqueKey();
  Timer? _debounce;

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return Column(children: [
      Padding(
        padding: const EdgeInsets.all(16),
        child: TextField(
          autofocus: true,
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search members'),
          onChanged: (v) {
            _debounce?.cancel();
            _debounce = Timer(const Duration(milliseconds: 300), () => setState(() {
                  _q = v.trim();
                  _key = UniqueKey();
                }));
          },
        ),
      ),
      Expanded(
        child: Loader<List>(
          key: _key,
          load: () async => (await app.api.get('/api/members?scope=all&q=${Uri.encodeQueryComponent(_q)}')) as List,
          builder: (context, list, _) {
            final others = list.where((m) => m['id'] != app.user?['id']).toList();
            return ListView.builder(
              itemCount: others.length,
              itemBuilder: (context, i) {
                final m = Map<String, dynamic>.from(others[i] as Map);
                return MemberTile(member: m, onTap: () => Navigator.pop(context, m));
              },
            );
          },
        ),
      ),
    ]);
  }
}
