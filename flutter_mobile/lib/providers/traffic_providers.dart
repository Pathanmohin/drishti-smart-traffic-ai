import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/traffic_models.dart';
import '../repositories/traffic_repository.dart';
import 'auth_provider.dart';

final trafficRepositoryProvider = Provider<TrafficRepository>(
  (ref) => TrafficRepository(ref.watch(apiClientProvider)),
);

final dashboardSummaryProvider =
    FutureProvider.autoDispose<DashboardSummary>((ref) {
  return ref.watch(trafficRepositoryProvider).getDashboardSummary();
});

final camerasProvider =
    FutureProvider.autoDispose<List<CameraModel>>((ref) async {
  final res = await ref.watch(trafficRepositoryProvider).listCameras();
  return res.items;
});

final cameraDetailProvider =
    FutureProvider.autoDispose.family<CameraModel, String>((ref, id) {
  return ref.watch(trafficRepositoryProvider).getCamera(id);
});

final violationStatusFilterProvider = StateProvider<String?>((ref) => null);
final violationSearchQueryProvider = StateProvider<String>((ref) => '');

final violationsProvider =
    FutureProvider.autoDispose<List<ViolationSummary>>((ref) async {
  final status = ref.watch(violationStatusFilterProvider);
  final query = ref.watch(violationSearchQueryProvider);
  final res = await ref.watch(trafficRepositoryProvider).listViolations(
        reviewStatus: status,
        registrationNumber: query,
      );
  return res.items;
});

final violationDetailProvider =
    FutureProvider.autoDispose.family<ViolationDetail, String>((ref, id) {
  return ref.watch(trafficRepositoryProvider).getViolationDetail(id);
});

final vehicleQueryProvider = StateProvider<String>((ref) => '');

final vehicleSearchProvider =
    FutureProvider.autoDispose<List<VehicleModel>>((ref) async {
  final query = ref.watch(vehicleQueryProvider).trim();
  if (query.length < 2) {
    return [];
  }
  return ref.watch(trafficRepositoryProvider).searchVehicles(query);
});

final notificationsProvider =
    FutureProvider.autoDispose<List<NotificationModel>>((ref) async {
  final res = await ref.watch(trafficRepositoryProvider).listNotifications();
  return res.items;
});
