import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/admin_models.dart';
import '../repositories/admin_repository.dart';
import 'auth_provider.dart';

final adminRepositoryProvider = Provider<AdminRepository>(
  (ref) => AdminRepository(ref.watch(apiClientProvider)),
);

final adminSummaryProvider = FutureProvider.autoDispose<DashboardSummary>(
  (ref) => ref.watch(adminRepositoryProvider).getDashboardSummary(),
);

final adminTrendsProvider = FutureProvider.autoDispose<DashboardTrends>(
  (ref) => ref.watch(adminRepositoryProvider).getDashboardTrends(days: 14),
);

final adminCamerasProvider = FutureProvider.autoDispose<List<CameraModel>>(
  (ref) async => (await ref.watch(adminRepositoryProvider).listCameras()).items,
);

final adminViolationPlateFilterProvider = StateProvider<String>((ref) => '');
final adminViolationStatusFilterProvider = StateProvider<String?>((ref) => null);
final adminViolationTypeFilterProvider = StateProvider<String?>((ref) => null);

final adminViolationsProvider =
    FutureProvider.autoDispose<List<ViolationSummary>>((ref) async {
  final plate = ref.watch(adminViolationPlateFilterProvider);
  final status = ref.watch(adminViolationStatusFilterProvider);
  final type = ref.watch(adminViolationTypeFilterProvider);
  final res = await ref.watch(adminRepositoryProvider).listViolations(
        registrationNumber: plate,
        reviewStatus: status,
        violationType: type,
      );
  return res.items;
});

final adminVehicleFilterProvider = StateProvider<String>((ref) => '');
final adminVehiclesProvider =
    FutureProvider.autoDispose<List<VehicleModel>>((ref) async {
  final plate = ref.watch(adminVehicleFilterProvider);
  return (await ref.watch(adminRepositoryProvider).listVehicles(plate: plate))
      .items;
});

final adminOfficersProvider = FutureProvider.autoDispose<List<OfficerSummary>>(
  (ref) async => (await ref.watch(adminRepositoryProvider).listOfficers()).items,
);

final adminDailyReportProvider = FutureProvider.autoDispose<ReportSummary>(
  (ref) => ref.watch(adminRepositoryProvider).getDailyReport(),
);

final adminMonthlyReportProvider = FutureProvider.autoDispose<ReportSummary>(
  (ref) => ref.watch(adminRepositoryProvider).getMonthlyReport(),
);

final adminAuditActionFilterProvider = StateProvider<String>((ref) => '');
final adminAuditLogsProvider =
    FutureProvider.autoDispose<List<AuditLogItem>>((ref) async {
  final action = ref.watch(adminAuditActionFilterProvider);
  return (await ref.watch(adminRepositoryProvider).listAuditLogs(action: action))
      .items;
});

final adminSettingsProvider = FutureProvider.autoDispose<List<SystemSettingItem>>(
  (ref) => ref.watch(adminRepositoryProvider).listSettings(),
);
