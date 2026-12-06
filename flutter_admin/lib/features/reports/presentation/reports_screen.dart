import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';

/// Daily/monthly analytics reports and audited CSV/PDF export actions.
class ReportsScreen extends ConsumerWidget {
  const ReportsScreen({super.key});

  Future<void> _export(
    BuildContext context,
    WidgetRef ref,
    String format,
  ) async {
    final bytes = await ref.read(adminRepositoryProvider).exportReport(format);
    if (!context.mounted) return;

    final preview = format == 'csv'
        ? utf8.decode(bytes, allowMalformed: true)
        : 'Generated PDF (${bytes.length} bytes) ready.';

    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Exported ${format.toUpperCase()} Report'),
        content: SizedBox(
          width: 560,
          child: SelectableText(
            preview.length > 2500 ? '${preview.substring(0, 2500)}\n...' : preview,
          ),
        ),
        actions: [
          if (format == 'csv')
            TextButton(
              onPressed: () {
                Clipboard.setData(ClipboardData(text: preview));
                Navigator.pop(ctx);
              },
              child: const Text('Copy CSV'),
            ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dailyAsync = ref.watch(adminDailyReportProvider);
    final monthlyAsync = ref.watch(adminMonthlyReportProvider);

    return ListView(
      children: [
        Row(
          children: [
            FilledButton.icon(
              onPressed: () => _export(context, ref, 'csv'),
              icon: const Icon(Icons.table_view_outlined),
              label: const Text('Export CSV'),
            ),
            const SizedBox(width: 12),
            OutlinedButton.icon(
              onPressed: () => _export(context, ref, 'pdf'),
              icon: const Icon(Icons.picture_as_pdf_outlined),
              label: const Text('Export PDF'),
            ),
          ],
        ),
        const SizedBox(height: 20),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(child: _ReportCard(title: 'Daily Summary', reportAsync: dailyAsync)),
            const SizedBox(width: 16),
            Expanded(child: _ReportCard(title: 'Monthly Summary', reportAsync: monthlyAsync)),
          ],
        ),
      ],
    );
  }
}

class _ReportCard extends StatelessWidget {
  const _ReportCard({required this.title, required this.reportAsync});

  final String title;
  final AsyncValue<ReportSummary> reportAsync;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: reportAsync.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => Text('Error: $e'),
          data: (rep) => Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                rep.periodLabel,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
              ),
              const SizedBox(height: 12),
              Text('Total Violations: ${rep.totalViolations}'),
              Text('Approved: ${rep.approvedCount}'),
              Text('Rejected: ${rep.rejectedCount}'),
              Text('Pending / Other: ${rep.pendingCount}'),
              const Divider(height: 20),
              ...rep.byViolationType.entries.map(
                (e) => Text('${e.key}: ${e.value}'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
