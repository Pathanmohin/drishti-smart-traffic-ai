import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';
import '../../../shared/widgets/kpi_card.dart';

/// Enterprise control room overview dashboard wired to live KPI & trend APIs.
class AdminDashboardScreen extends ConsumerWidget {
  const AdminDashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final summaryAsync = ref.watch(adminSummaryProvider);
    final trendsAsync = ref.watch(adminTrendsProvider);

    return summaryAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (err, _) => Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Failed to load dashboard: $err'),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: () {
                ref.invalidate(adminSummaryProvider);
                ref.invalidate(adminTrendsProvider);
              },
              child: const Text('Retry'),
            ),
          ],
        ),
      ),
      data: (summary) => ListView(
        children: [
          LayoutBuilder(
            builder: (context, constraints) {
              final cols = constraints.maxWidth >= 1100
                  ? 4
                  : constraints.maxWidth >= 700
                      ? 2
                      : 1;
              return GridView(
                gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: cols,
                  mainAxisSpacing: 16,
                  crossAxisSpacing: 16,
                  mainAxisExtent: 156,
                ),
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                children: [
                  AdminKpiCard(
                    title: 'Active / Total Cameras',
                    value: '${summary.activeCameras} / ${summary.totalCameras}',
                    subtitle: '${summary.inactiveCameras} inactive',
                    icon: Icons.videocam_rounded,
                    accentColor: AdminTheme.primaryIndigo,
                  ),
                  AdminKpiCard(
                    title: 'Vehicles Detected',
                    value: '${summary.totalVehiclesDetected}',
                    subtitle: 'Tracked Registry',
                    icon: Icons.directions_car_rounded,
                    accentColor: const Color(0xFF0284C7),
                  ),
                  AdminKpiCard(
                    title: 'Pending Reviews',
                    value: '${summary.pendingReviews}',
                    subtitle: 'Total: ${summary.totalViolations}',
                    icon: Icons.pending_actions_rounded,
                    accentColor: AdminTheme.warningAmber,
                  ),
                  AdminKpiCard(
                    title: 'Approved / Rejected',
                    value: '${summary.approvedViolations} / ${summary.rejectedViolations}',
                    subtitle: 'Officer Decisions',
                    icon: Icons.verified_rounded,
                    accentColor: AdminTheme.successGreen,
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 20),
          trendsAsync.when(
            loading: () => const Card(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              ),
            ),
            error: (e, _) => Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Text('Trends unavailable: $e'),
              ),
            ),
            data: (trends) => _TrendsAndCategoryRow(trends: trends),
          ),
          const SizedBox(height: 20),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Recent Violations',
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  const SizedBox(height: 12),
                  if (summary.recentViolations.isEmpty)
                    const Text(
                      'No violations recorded yet.',
                      style: TextStyle(color: Color(0xFF64748B)),
                    )
                  else
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: DataTable(
                        columns: const [
                          DataColumn(label: Text('Ref Code')),
                          DataColumn(label: Text('Plate')),
                          DataColumn(label: Text('Category')),
                          DataColumn(label: Text('Camera')),
                          DataColumn(label: Text('Confidence')),
                          DataColumn(label: Text('Review Status')),
                        ],
                        rows: summary.recentViolations
                            .map(
                              (v) => DataRow(
                                cells: [
                                  DataCell(Text(v.referenceCode)),
                                  DataCell(Text(v.registrationNumber ?? 'PENDING')),
                                  DataCell(Text(v.violationType)),
                                  DataCell(Text(v.cameraName ?? '-')),
                                  DataCell(Text('${(v.confidence * 100).toStringAsFixed(0)}%')),
                                  DataCell(Chip(label: Text(v.reviewStatus))),
                                ],
                              ),
                            )
                            .toList(),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _TrendsAndCategoryRow extends StatelessWidget {
  const _TrendsAndCategoryRow({required this.trends});

  final DashboardTrends trends;

  @override
  Widget build(BuildContext context) {
    final maxDaily = trends.dailySeries.fold<int>(
      1,
      (prev, item) => item.total > prev ? item.total : prev,
    );
    final maxCat = trends.categoryTotals.values.fold<int>(
      1,
      (prev, v) => v > prev ? v : prev,
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final sideBySide = constraints.maxWidth >= 900;
        final trendCard = Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '14-Day Violation Trend',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 16),
                SizedBox(
                  height: 140,
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: trends.dailySeries.map((pt) {
                      final ratio = pt.total / maxDaily;
                      return Expanded(
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 3),
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.end,
                            children: [
                              Text('${pt.total}', style: const TextStyle(fontSize: 10)),
                              const SizedBox(height: 4),
                              Container(
                                height: 95 * ratio + 4,
                                decoration: BoxDecoration(
                                  color: AdminTheme.primaryIndigo,
                                  borderRadius: BorderRadius.circular(4),
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                pt.date.substring(5),
                                style: const TextStyle(fontSize: 9, color: Color(0xFF64748B)),
                              ),
                            ],
                          ),
                        ),
                      );
                    }).toList(),
                  ),
                ),
              ],
            ),
          ),
        );

        final categoryCard = Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Violations by Category',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 16),
                if (trends.categoryTotals.isEmpty)
                  const Text('No category data yet.', style: TextStyle(color: Color(0xFF64748B)))
                else
                  ...trends.categoryTotals.entries.map(
                    (e) => Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(e.key.replaceAll('_', ' ').toUpperCase()),
                              Text('${e.value}', style: const TextStyle(fontWeight: FontWeight.w600)),
                            ],
                          ),
                          const SizedBox(height: 4),
                          LinearProgressIndicator(value: e.value / maxCat),
                        ],
                      ),
                    ),
                  ),
              ],
            ),
          ),
        );

        if (!sideBySide) {
          return Column(
            children: [
              trendCard,
              const SizedBox(height: 16),
              categoryCard,
            ],
          );
        }
        return Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(flex: 3, child: trendCard),
            const SizedBox(width: 16),
            Expanded(flex: 2, child: categoryCard),
          ],
        );
      },
    );
  }
}
