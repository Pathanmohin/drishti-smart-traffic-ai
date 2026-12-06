import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../providers/admin_providers.dart';
import '../../../shared/utils/browser_io.dart';

/// Violation monitoring, search/filtering, evidence inspection, and review dialog.
class ViolationsManagementScreen extends ConsumerWidget {
  const ViolationsManagementScreen({super.key});

  Future<void> _openReviewModal(
    BuildContext context,
    WidgetRef ref,
    String violationId,
  ) async {
    final detail =
        await ref.read(adminRepositoryProvider).getViolationDetail(violationId);
    if (!context.mounted) return;

    final remarksCtrl = TextEditingController();
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Violation ${detail.referenceCode}'),
        content: SizedBox(
          width: 520,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('Plate: ${detail.registrationNumber ?? "PENDING"}'),
                Text('Category: ${detail.violationType}'),
                Text('Camera: ${detail.cameraName ?? detail.cameraId}'),
                Text('Status: ${detail.reviewStatus} | Challan: ${detail.challanStatus}'),
                if (detail.metadataJson['fine_amount_inr'] != null)
                  Text('Fine: INR ${detail.metadataJson['fine_amount_inr']}'),
                if (detail.metadataJson['latitude'] != null &&
                    detail.metadataJson['longitude'] != null)
                  Text(
                    'GPS: ${detail.metadataJson['latitude']}, ${detail.metadataJson['longitude']}',
                  ),
                if (detail.metadataJson['citizen_appeal'] is Map) ...[
                  const SizedBox(height: 6),
                  Text(
                    'Citizen Appeal: ${(detail.metadataJson['citizen_appeal'] as Map)['reason'] ?? ''}',
                    style: const TextStyle(
                      color: AdminTheme.warningAmber,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
                if (detail.evidence != null)
                  Text('Checksum: ${detail.evidence!.checksum}'),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: () async {
                    final pdf = await ref
                        .read(adminRepositoryProvider)
                        .downloadChallanPdf(violationId);
                    await triggerBytesDownload(
                      pdf,
                      'echallan_${detail.referenceCode}.pdf',
                      'application/pdf',
                    );
                  },
                  icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                  label: const Text('Download E-Challan PDF'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: remarksCtrl,
                  maxLines: 3,
                  decoration: const InputDecoration(
                    labelText: 'Reviewer Remarks',
                  ),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close'),
          ),
          OutlinedButton(
            onPressed: () async {
              await ref.read(adminRepositoryProvider).reviewViolation(
                    id: violationId,
                    action: 'manual_verification_required',
                    remarks: remarksCtrl.text.trim(),
                  );
              ref.invalidate(adminViolationsProvider);
              ref.invalidate(adminSummaryProvider);
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Manual Check'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: AdminTheme.dangerRed),
            onPressed: () async {
              await ref.read(adminRepositoryProvider).reviewViolation(
                    id: violationId,
                    action: 'rejected',
                    remarks: remarksCtrl.text.trim(),
                  );
              ref.invalidate(adminViolationsProvider);
              ref.invalidate(adminSummaryProvider);
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Reject'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: AdminTheme.successGreen),
            onPressed: () async {
              await ref.read(adminRepositoryProvider).reviewViolation(
                    id: violationId,
                    action: 'approved',
                    remarks: remarksCtrl.text.trim(),
                  );
              ref.invalidate(adminViolationsProvider);
              ref.invalidate(adminSummaryProvider);
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Approve'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final listAsync = ref.watch(adminViolationsProvider);
    final statusFilter = ref.watch(adminViolationStatusFilterProvider);
    final typeFilter = ref.watch(adminViolationTypeFilterProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            SizedBox(
              width: 260,
              child: TextField(
                decoration: const InputDecoration(
                  hintText: 'Search registration number...',
                  prefixIcon: Icon(Icons.search),
                ),
                onChanged: (v) =>
                    ref.read(adminViolationPlateFilterProvider.notifier).state = v,
              ),
            ),
            SizedBox(
              width: 210,
              child: DropdownButtonFormField<String?>(
                initialValue: statusFilter,
                decoration: const InputDecoration(labelText: 'Review Status'),
                items: const [
                  DropdownMenuItem(value: null, child: Text('All Statuses')),
                  DropdownMenuItem(value: 'pending', child: Text('Pending')),
                  DropdownMenuItem(
                    value: 'manual_verification_required',
                    child: Text('Manual Check'),
                  ),
                  DropdownMenuItem(value: 'approved', child: Text('Approved')),
                  DropdownMenuItem(value: 'rejected', child: Text('Rejected')),
                  DropdownMenuItem(value: 'appealed', child: Text('Appealed')),
                ],
                onChanged: (v) =>
                    ref.read(adminViolationStatusFilterProvider.notifier).state = v,
              ),
            ),
            SizedBox(
              width: 210,
              child: DropdownButtonFormField<String?>(
                initialValue: typeFilter,
                decoration: const InputDecoration(labelText: 'Violation Type'),
                items: const [
                  DropdownMenuItem(value: null, child: Text('All Categories')),
                  DropdownMenuItem(value: 'no_helmet', child: Text('No Helmet')),
                  DropdownMenuItem(value: 'triple_riding', child: Text('Triple Riding')),
                  DropdownMenuItem(value: 'no_seatbelt', child: Text('No Seatbelt')),
                  DropdownMenuItem(value: 'red_light', child: Text('Red Light')),
                  DropdownMenuItem(value: 'wrong_side', child: Text('Wrong Side')),
                  DropdownMenuItem(value: 'tampered_plate', child: Text('Tampered Plate')),
                  DropdownMenuItem(value: 'illegal_parking', child: Text('Illegal Parking')),
                  DropdownMenuItem(value: 'zebra_crossing', child: Text('Zebra Crossing')),
                ],
                onChanged: (v) =>
                    ref.read(adminViolationTypeFilterProvider.notifier).state = v,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: listAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (items) {
                if (items.isEmpty) {
                  return const Center(child: Text('No violations match current filters.'));
                }
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: DataTable(
                    columns: const [
                      DataColumn(label: Text('Ref')),
                      DataColumn(label: Text('Plate')),
                      DataColumn(label: Text('Type')),
                      DataColumn(label: Text('Camera')),
                      DataColumn(label: Text('Confidence')),
                      DataColumn(label: Text('Status')),
                      DataColumn(label: Text('Challan')),
                      DataColumn(label: Text('Action')),
                    ],
                    rows: items
                        .map(
                          (v) => DataRow(
                            cells: [
                              DataCell(Text(v.referenceCode)),
                              DataCell(Text(v.registrationNumber ?? 'PENDING')),
                              DataCell(Text(v.violationType)),
                              DataCell(Text(v.cameraName ?? '-')),
                              DataCell(Text('${(v.confidence * 100).toStringAsFixed(0)}%')),
                              DataCell(Chip(label: Text(v.reviewStatus))),
                              DataCell(Text(v.challanStatus)),
                              DataCell(
                                TextButton(
                                  onPressed: () =>
                                      _openReviewModal(context, ref, v.id),
                                  child: const Text('Review'),
                                ),
                              ),
                            ],
                          ),
                        )
                        .toList(),
                  ),
                );
              },
            ),
          ),
        ),
      ],
    );
  }
}
