import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../models/admin_models.dart';
import '../services/api_client.dart';

/// Repository encapsulating all admin & control-room REST operations.
class AdminRepository {
  AdminRepository(this._apiClient);

  final ApiClient _apiClient;

  Future<DashboardSummary> getDashboardSummary() async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>('/dashboard/summary');
    return DashboardSummary.fromJson(resp.data!);
  }

  Future<DashboardTrends> getDashboardTrends({int days = 14}) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/dashboard/trends',
      queryParameters: {'days': days},
    );
    return DashboardTrends.fromJson(resp.data!);
  }

  Future<PaginatedResult<CameraModel>> listCameras() async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/cameras',
      queryParameters: {'page': 1, 'page_size': 100},
    );
    return PaginatedResult.fromJson(resp.data!, CameraModel.fromJson);
  }

  Future<CameraModel> createCamera(Map<String, dynamic> payload) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/cameras',
      data: payload,
    );
    return CameraModel.fromJson(resp.data!);
  }

  Future<void> deactivateCamera(String id) async {
    await _apiClient.dio.delete<void>('/cameras/$id');
  }

  Future<Map<String, dynamic>> testCameraConnection(String id) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/cameras/$id/test-connection',
    );
    return resp.data!;
  }

  Future<Uint8List?> fetchCameraLiveFrame(String cameraId) async {
    try {
      final resp = await _apiClient.dio.get<List<int>>(
        '/cameras/$cameraId/live-frame',
        options: Options(responseType: ResponseType.bytes),
      );
      if (resp.data == null || resp.data!.isEmpty) return null;
      return Uint8List.fromList(resp.data!);
    } on DioException {
      return null;
    }
  }

  Future<List<Map<String, dynamic>>> listLatestMobileScans() async {
    final resp = await _apiClient.dio.get<List<dynamic>>('/mobile-scan/latest');
    return (resp.data ?? []).cast<Map<String, dynamic>>();
  }

  Future<PaginatedResult<ViolationSummary>> listViolations({
    String? registrationNumber,
    String? violationType,
    String? reviewStatus,
  }) async {
    final params = <String, dynamic>{'page': 1, 'page_size': 50};
    if (registrationNumber != null && registrationNumber.trim().isNotEmpty) {
      params['registration_number'] = registrationNumber.trim();
    }
    if (violationType != null && violationType.isNotEmpty) {
      params['violation_type'] = violationType;
    }
    if (reviewStatus != null && reviewStatus.isNotEmpty) {
      params['review_status'] = reviewStatus;
    }
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/violations',
      queryParameters: params,
    );
    return PaginatedResult.fromJson(resp.data!, ViolationSummary.fromJson);
  }

  Future<ViolationDetail> getViolationDetail(String id) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>('/violations/$id');
    return ViolationDetail.fromJson(resp.data!);
  }

  Future<ViolationDetail> reviewViolation({
    required String id,
    required String action,
    String? remarks,
  }) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/violations/$id/review',
      data: {'action': action, 'remarks': remarks},
    );
    return ViolationDetail.fromJson(resp.data!);
  }

  Future<Uint8List> fetchEvidenceMedia(String evidenceId, String artifact) async {
    final resp = await _apiClient.dio.get<List<int>>(
      '/evidence/$evidenceId/media/$artifact',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(resp.data ?? const []);
  }

  Future<Map<String, dynamic>> verifyEvidence(String evidenceId) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/evidence/$evidenceId/verify',
    );
    return resp.data!;
  }

  Future<PaginatedResult<VehicleModel>> listVehicles({String? plate}) async {
    final params = <String, dynamic>{'page': 1, 'page_size': 50};
    if (plate != null && plate.trim().isNotEmpty) {
      params['registration_number'] = plate.trim();
    }
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/vehicles',
      queryParameters: params,
    );
    return PaginatedResult.fromJson(resp.data!, VehicleModel.fromJson);
  }

  Future<VehicleDetailModel> getVehicleDetail(String vehicleId) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/vehicles/$vehicleId',
    );
    return VehicleDetailModel.fromJson(resp.data!);
  }

  Future<VehicleDetailModel> updateVehicle(
    String vehicleId, {
    String? registrationNumber,
    String? vehicleType,
  }) async {
    final resp = await _apiClient.dio.patch<Map<String, dynamic>>(
      '/vehicles/$vehicleId',
      data: {
        if (registrationNumber != null && registrationNumber.trim().isNotEmpty)
          'registration_number': registrationNumber.trim(),
        if (vehicleType != null && vehicleType.trim().isNotEmpty)
          'vehicle_type': vehicleType.trim(),
      },
    );
    return VehicleDetailModel.fromJson(resp.data!);
  }

  Future<void> deleteVehicle(String vehicleId) async {
    await _apiClient.dio.delete<void>('/vehicles/$vehicleId');
  }

  Future<Uint8List?> fetchVehiclePhoto(
    String vehicleId, {
    String kind = 'vehicle',
  }) async {
    try {
      final resp = await _apiClient.dio.get<List<int>>(
        '/vehicles/$vehicleId/photo',
        queryParameters: {'kind': kind},
        options: Options(responseType: ResponseType.bytes),
      );
      if (resp.data == null || resp.data!.isEmpty) return null;
      return Uint8List.fromList(resp.data!);
    } on DioException {
      return null;
    }
  }

  Future<Uint8List?> fetchVehiclePlatePhoto(
    String plateId, {
    String kind = 'vehicle',
  }) async {
    try {
      final resp = await _apiClient.dio.get<List<int>>(
        '/vehicles/plates/$plateId/photo',
        queryParameters: {'kind': kind},
        options: Options(responseType: ResponseType.bytes),
      );
      if (resp.data == null || resp.data!.isEmpty) return null;
      return Uint8List.fromList(resp.data!);
    } on DioException {
      return null;
    }
  }

  Future<PaginatedResult<OfficerSummary>> listOfficers({String? search}) async {
    final params = <String, dynamic>{'page': 1, 'page_size': 50};
    if (search != null && search.trim().isNotEmpty) {
      params['search'] = search.trim();
    }
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/users',
      queryParameters: params,
    );
    return PaginatedResult.fromJson(resp.data!, OfficerSummary.fromJson);
  }

  Future<OfficerSummary> createOfficer(Map<String, dynamic> payload) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/users',
      data: payload,
    );
    return OfficerSummary.fromJson(resp.data!);
  }

  Future<OfficerSummary> toggleOfficerActive(String id, bool isActive) async {
    final resp = await _apiClient.dio.put<Map<String, dynamic>>(
      '/users/$id',
      data: {'is_active': isActive},
    );
    return OfficerSummary.fromJson(resp.data!);
  }

  Future<ReportSummary> getDailyReport() async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>('/reports/daily');
    return ReportSummary.fromJson(resp.data!);
  }

  Future<ReportSummary> getMonthlyReport() async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>('/reports/monthly');
    return ReportSummary.fromJson(resp.data!);
  }

  Future<Uint8List> exportReport(String format) async {
    final resp = await _apiClient.dio.get<List<int>>(
      '/reports/export',
      queryParameters: {'format': format},
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(resp.data ?? const []);
  }

  Future<PaginatedResult<AuditLogItem>> listAuditLogs({String? action}) async {
    final params = <String, dynamic>{'page': 1, 'page_size': 50};
    if (action != null && action.trim().isNotEmpty) {
      params['action'] = action.trim();
    }
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/audit-logs',
      queryParameters: params,
    );
    return PaginatedResult.fromJson(resp.data!, AuditLogItem.fromJson);
  }

  Future<List<SystemSettingItem>> listSettings() async {
    final resp = await _apiClient.dio.get<List<dynamic>>('/settings');
    return (resp.data ?? [])
        .map((e) => SystemSettingItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<SystemSettingItem> updateSetting(
    String key,
    Map<String, dynamic> value,
  ) async {
    final resp = await _apiClient.dio.put<Map<String, dynamic>>(
      '/settings/$key',
      data: {'value': value},
    );
    return SystemSettingItem.fromJson(resp.data!);
  }

  Future<List<WatchlistEntryModel>> listWatchlist() async {
    final resp = await _apiClient.dio.get<List<dynamic>>('/watchlist');
    return (resp.data ?? [])
        .map((e) => WatchlistEntryModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<WatchlistEntryModel> addWatchlistEntry({
    required String registrationNumber,
    required String category,
    required String reason,
    required String severity,
  }) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/watchlist',
      data: {
        'registration_number': registrationNumber,
        'category': category,
        'reason': reason,
        'severity': severity,
      },
    );
    return WatchlistEntryModel.fromJson(resp.data!);
  }

  Future<void> removeWatchlistEntry(String id) async {
    await _apiClient.dio.delete<void>('/watchlist/$id');
  }

  Future<Uint8List> downloadChallanPdf(String violationId) async {
    final resp = await _apiClient.dio.get<List<int>>(
      '/violations/$violationId/challan-pdf',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(resp.data ?? const []);
  }

  Future<VideoAnalyzeResultModel> analyzeTrafficVideo({
    required Uint8List bytes,
    required String filename,
    String cameraCode = 'JPR-VIDEO-001',
    bool saveRecords = true,
  }) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: filename),
      'camera_code': cameraCode,
      'save_records': saveRecords.toString(),
    });
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/mobile-scan/analyze-video',
      data: formData,
      options: Options(contentType: 'multipart/form-data'),
    );
    return VideoAnalyzeResultModel.fromJson(resp.data!);
  }

  Future<StorageStatsModel> getStorageStats() async {
    final resp =
        await _apiClient.dio.get<Map<String, dynamic>>('/admin/storage/stats');
    return StorageStatsModel.fromJson(resp.data!);
  }

  Future<Map<String, dynamic>> cleanupVehicleStorage({
    int? retentionDays,
  }) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/admin/storage/cleanup',
      queryParameters:
          retentionDays != null ? {'retention_days': retentionDays} : null,
    );
    return resp.data!;
  }

  Future<List<PublicChallanModel>> lookupPublicChallans(
    String registrationNumber,
  ) async {
    final resp = await _apiClient.dio.get<List<dynamic>>(
      '/public/challans',
      queryParameters: {'registration_number': registrationNumber.trim()},
    );
    return (resp.data ?? [])
        .map((e) => PublicChallanModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<PublicChallanModel> submitPublicAppeal({
    required String referenceCode,
    required String registrationNumber,
    required String reason,
    String? contact,
  }) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/public/challans/$referenceCode/appeal',
      data: {
        'registration_number': registrationNumber,
        'reason': reason,
        if (contact != null && contact.trim().isNotEmpty)
          'contact': contact.trim(),
      },
    );
    return PublicChallanModel.fromJson(resp.data!);
  }

  Future<Uint8List> downloadPublicChallanPdf(
    String referenceCode,
    String registrationNumber,
  ) async {
    final resp = await _apiClient.dio.get<List<int>>(
      '/public/challans/$referenceCode/pdf',
      queryParameters: {'registration_number': registrationNumber},
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(resp.data ?? const []);
  }
}
