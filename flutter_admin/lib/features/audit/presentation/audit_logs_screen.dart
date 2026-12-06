import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../providers/admin_providers.dart';

/// Security and officer action audit trail table.
class AuditLogsScreen extends ConsumerWidget {
  const AuditLogsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final logsAsync = ref.watch(adminAuditLogsProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SizedBox(
          width: 320,
          child: TextField(
            decoration: const InputDecoration(
              hintText: 'Filter by action (e.g. violation.review)...',
              prefixIcon: Icon(Icons.search),
            ),
            onChanged: (v) =>
                ref.read(adminAuditActionFilterProvider.notifier).state = v,
          ),
        ),
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: logsAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (logs) => SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: DataTable(
                  columns: const [
                    DataColumn(label: Text('Timestamp')),
                    DataColumn(label: Text('Actor')),
                    DataColumn(label: Text('Action')),
                    DataColumn(label: Text('Resource')),
                    DataColumn(label: Text('Status')),
                  ],
                  rows: logs
                      .map(
                        (a) => DataRow(
                          cells: [
                            DataCell(Text(a.createdAt.toLocal().toString())),
                            DataCell(Text(a.actorEmail ?? '-')),
                            DataCell(Text(a.action)),
                            DataCell(Text('${a.resourceType}:${a.resourceId ?? "-"}')),
                            DataCell(Chip(label: Text(a.status))),
                          ],
                        ),
                      )
                      .toList(),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}
