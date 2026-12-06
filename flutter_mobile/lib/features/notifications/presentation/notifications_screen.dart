import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../providers/traffic_providers.dart';

/// Officer alert notifications feed.
class NotificationsScreen extends ConsumerWidget {
  const NotificationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final notifAsync = ref.watch(notificationsProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Notifications')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(notificationsProvider.future),
        child: notifAsync.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (err, _) => Center(child: Text('Failed to load alerts: $err')),
          data: (items) {
            if (items.isEmpty) {
              return ListView(
                children: const [
                  SizedBox(height: 100),
                  Center(child: Text('No notifications yet.')),
                ],
              );
            }
            return ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: items.length,
              itemBuilder: (context, idx) {
                final n = items[idx];
                return Card(
                  margin: const EdgeInsets.only(bottom: 10),
                  child: ListTile(
                    leading: Icon(
                      n.isRead
                          ? Icons.notifications_none
                          : Icons.notifications_active_rounded,
                      color: n.isRead ? Colors.grey : Colors.amber.shade800,
                    ),
                    title: Text(
                      n.title,
                      style: TextStyle(
                        fontWeight:
                            n.isRead ? FontWeight.w400 : FontWeight.w700,
                      ),
                    ),
                    subtitle: Text(n.message),
                    onTap: () async {
                      if (!n.isRead) {
                        await ref
                            .read(trafficRepositoryProvider)
                            .markNotificationRead(n.id);
                        ref.invalidate(notificationsProvider);
                      }
                      if (n.violationId != null && context.mounted) {
                        context.push('/violations/${n.violationId}');
                      }
                    },
                  ),
                );
              },
            );
          },
        ),
      ),
    );
  }
}
