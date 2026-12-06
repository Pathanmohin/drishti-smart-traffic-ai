import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/app_theme.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/traffic_providers.dart';

/// Filterable violation queue for field officers and supervisors.
class ViolationListScreen extends ConsumerWidget {
  const ViolationListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final statusFilter = ref.watch(violationStatusFilterProvider);
    final listAsync = ref.watch(violationsProvider);

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: TextField(
            decoration: const InputDecoration(
              hintText: 'Search by registration plate (e.g. RJ14)...',
              prefixIcon: Icon(Icons.search),
            ),
            onChanged: (val) =>
                ref.read(violationSearchQueryProvider.notifier).state = val,
          ),
        ),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
          child: Row(
            children: [
              for (final entry in <String?, String>{
                null: 'All',
                'pending': 'Pending',
                'manual_verification_required': 'Manual Check',
                'approved': 'Approved',
                'rejected': 'Rejected',
              }.entries)
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: FilterChip(
                    label: Text(entry.value),
                    selected: statusFilter == entry.key,
                    onSelected: (_) => ref
                        .read(violationStatusFilterProvider.notifier)
                        .state = entry.key,
                  ),
                ),
            ],
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(violationsProvider.future),
            child: listAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (items) {
                if (items.isEmpty) {
                  return ListView(
                    children: const [
                      SizedBox(height: 100),
                      Center(child: Text('No violations match your filters.')),
                    ],
                  );
                }
                return ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: items.length,
                  itemBuilder: (context, idx) {
                    final v = items[idx];
                    return Card(
                      margin: const EdgeInsets.only(bottom: 10),
                      child: ListTile(
                        contentPadding: const EdgeInsets.all(14),
                        title: Text(
                          '${v.registrationNumber ?? "UNVERIFIED PLATE"} • ${v.violationType.replaceAll("_", " ").toUpperCase()}',
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                        subtitle: Text(
                          '${v.cameraName ?? v.referenceCode}\n'
                          'Status: ${v.reviewStatus} • AI ${(v.confidence * 100).toStringAsFixed(0)}%',
                        ),
                        isThreeLine: true,
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => context.push('/violations/${v.id}'),
                      ),
                    );
                  },
                );
              },
            ),
          ),
        ),
      ],
    );
  }
}

/// Violation detail screen with evidence viewer link and officer review actions.
class ViolationDetailScreen extends ConsumerStatefulWidget {
  const ViolationDetailScreen({super.key, required this.violationId});

  final String violationId;

  @override
  ConsumerState<ViolationDetailScreen> createState() =>
      _ViolationDetailScreenState();
}

class _ViolationDetailScreenState extends ConsumerState<ViolationDetailScreen> {
  bool _submitting = false;

  Future<void> _openReviewDialog(String action, String title) async {
    final remarksCtrl = TextEditingController();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: TextField(
          controller: remarksCtrl,
          maxLines: 3,
          decoration: const InputDecoration(
            labelText: 'Officer Remarks',
            hintText: 'Enter verification notes or reason...',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Confirm'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() => _submitting = true);
    try {
      await ref.read(trafficRepositoryProvider).reviewViolation(
            violationId: widget.violationId,
            action: action,
            remarks: remarksCtrl.text.trim(),
          );
      ref.invalidate(violationDetailProvider(widget.violationId));
      ref.invalidate(violationsProvider);
      ref.invalidate(dashboardSummaryProvider);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Violation marked as $action.')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Review failed: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final detailAsync = ref.watch(violationDetailProvider(widget.violationId));
    final canReview =
        ref.watch(authProvider).valueOrNull?.hasPermission('violations:review') ??
            false;

    return Scaffold(
      appBar: AppBar(title: const Text('Violation Details')),
      body: detailAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (err, _) => Center(child: Text('Error loading violation: $err')),
        data: (v) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      v.registrationNumber ?? 'Plate Pending Review',
                      style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                            fontWeight: FontWeight.w700,
                            color: AppTheme.primaryNavy,
                          ),
                    ),
                    const SizedBox(height: 8),
                    Text('Reference: ${v.referenceCode}'),
                    Text('Category: ${v.violationType.replaceAll("_", " ")}'),
                    Text('Vehicle Type: ${v.vehicleType ?? "unknown"}'),
                    Text('Camera: ${v.cameraName ?? v.cameraId}'),
                    Text('Location: ${v.cameraLocation ?? "-"}'),
                    Text('Detected: ${v.detectedAt.toLocal()}'),
                    Text('AI Confidence: ${(v.confidence * 100).toStringAsFixed(1)}%'),
                    if (v.signalState != null) Text('Signal State: ${v.signalState}'),
                    const Divider(height: 20),
                    Text(
                      'Review Status: ${v.reviewStatus.toUpperCase()}',
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    Text('Challan Status: ${v.challanStatus}'),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            if (v.evidence != null)
              FilledButton.icon(
                onPressed: () => context.push('/evidence/${v.evidence!.id}'),
                icon: const Icon(Icons.photo_library_rounded),
                label: const Text('Inspect Evidence & Checksum'),
              ),
            if (canReview) ...[
              const SizedBox(height: 16),
              Text(
                'Officer Actions',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        backgroundColor: AppTheme.successGreen,
                      ),
                      onPressed: _submitting
                          ? null
                          : () => _openReviewDialog('approved', 'Approve Violation'),
                      child: const Text('Approve'),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        backgroundColor: AppTheme.dangerRed,
                      ),
                      onPressed: _submitting
                          ? null
                          : () => _openReviewDialog('rejected', 'Reject Violation'),
                      child: const Text('Reject'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              OutlinedButton(
                onPressed: _submitting
                    ? null
                    : () => _openReviewDialog(
                          'manual_verification_required',
                          'Request Manual Verification',
                        ),
                child: const Text('Request Manual Verification'),
              ),
            ],
            const SizedBox(height: 20),
            Text(
              'Review History (${v.reviews.length})',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
            ),
            const SizedBox(height: 8),
            ...v.reviews.map(
              (r) => Card(
                child: ListTile(
                  title: Text('${r.action.toUpperCase()} by ${r.reviewerName ?? "Officer"}'),
                  subtitle: Text('${r.remarks ?? "No remarks"}\n${r.reviewedAt.toLocal()}'),
                  isThreeLine: true,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
