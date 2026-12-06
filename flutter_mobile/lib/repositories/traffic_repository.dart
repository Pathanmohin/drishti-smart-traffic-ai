import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../models/traffic_models.dart';
import '../services/api_client.dart';

/// Repository encapsulating all traffic operational REST calls for Mobile.
class TrafficRepository {
  TrafficRepository(this._apiClient);

  final ApiClient _apiClient;

  Future<DashboardSummary> getDashboardSummary() async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/dashboard/summary',
    );
    return DashboardSummary.fromJson(resp.data!);
  }

  Future<PaginatedResult<CameraModel>> listCameras({int page = 1}) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/cameras',
      queryParameters: {'page': page, 'page_size': 50},
    );
    return PaginatedResult.fromJson(resp.data!, CameraModel.fromJson);
  }

  Future<CameraModel> getCamera(String id) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>('/cameras/$id');
    return CameraModel.fromJson(resp.data!);
  }

  Future<Map<String, dynamic>> testCameraConnection(String id) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/cameras/$id/test-connection',
    );
    return resp.data!;
  }

  Future<PaginatedResult<ViolationSummary>> listViolations({
    String? registrationNumber,
    String? reviewStatus,
    String? violationType,
    int page = 1,
  }) async {
    final params = <String, dynamic>{'page': page, 'page_size': 30};
    if (registrationNumber != null && registrationNumber.trim().isNotEmpty) {
      params['registration_number'] = registrationNumber.trim();
    }
    if (reviewStatus != null && reviewStatus.isNotEmpty) {
      params['review_status'] = reviewStatus;
    }
    if (violationType != null && violationType.isNotEmpty) {
      params['violation_type'] = violationType;
    }
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/violations',
      queryParameters: params,
    );
    return PaginatedResult.fromJson(resp.data!, ViolationSummary.fromJson);
  }

  Future<ViolationDetail> getViolationDetail(String id) async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/violations/$id',
    );
    return ViolationDetail.fromJson(resp.data!);
  }

  Future<ViolationDetail> reviewViolation({
    required String violationId,
    required String action,
    String? remarks,
  }) async {
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/violations/$violationId/review',
      data: {'action': action, 'remarks': remarks},
    );
    return ViolationDetail.fromJson(resp.data!);
  }

  Future<List<VehicleModel>> searchVehicles(String registrationNumber) async {
    final resp = await _apiClient.dio.get<List<dynamic>>(
      '/vehicles/search',
      queryParameters: {'registration_number': registrationNumber.trim()},
    );
    return (resp.data ?? [])
        .map((e) => VehicleModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<Uint8List?> fetchVehiclePhoto(String vehicleId) async {
    try {
      final resp = await _apiClient.dio.get<List<int>>(
        '/vehicles/$vehicleId/photo',
        options: Options(responseType: ResponseType.bytes),
      );
      if (resp.data == null || resp.data!.isEmpty) return null;
      return Uint8List.fromList(resp.data!);
    } on DioException {
      return null;
    }
  }

  Future<PaginatedResult<NotificationModel>> listNotifications() async {
    final resp = await _apiClient.dio.get<Map<String, dynamic>>(
      '/notifications',
      queryParameters: {'page': 1, 'page_size': 50},
    );
    return PaginatedResult.fromJson(resp.data!, NotificationModel.fromJson);
  }

  Future<void> markNotificationRead(String id) async {
    await _apiClient.dio.post<void>('/notifications/$id/read');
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

  Future<MobileFrameScanResponse> scanCameraFrame({
    required Uint8List jpegBytes,
    bool saveRecords = true,
    String cameraCode = 'JPR-MOBILE-001',
    String? locationLabel,
    int? cooldownSeconds,
  }) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(jpegBytes, filename: 'mobile_scan.jpg'),
      'camera_code': cameraCode,
      'save_records': saveRecords.toString(),
      if (locationLabel != null && locationLabel.trim().isNotEmpty)
        'location_label': locationLabel.trim(),
      if (cooldownSeconds != null) 'cooldown_seconds': cooldownSeconds.toString(),
    });
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/mobile-scan/frame',
      data: formData,
      options: Options(contentType: 'multipart/form-data'),
    );
    return MobileFrameScanResponse.fromJson(resp.data!);
  }

  Future<ViolationDetail> flagViolation({
    required Uint8List jpegBytes,
    required String violationType,
    String cameraCode = 'JPR-MOBILE-001',
    String? registrationNumber,
    String vehicleType = 'other',
    String? locationLabel,
    String? notes,
  }) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(jpegBytes, filename: 'flag_violation.jpg'),
      'violation_type': violationType,
      'camera_code': cameraCode,
      'vehicle_type': vehicleType,
      if (registrationNumber != null && registrationNumber.trim().isNotEmpty)
        'registration_number': registrationNumber.trim().toUpperCase(),
      if (locationLabel != null && locationLabel.trim().isNotEmpty)
        'location_label': locationLabel.trim(),
      if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
    });
    final resp = await _apiClient.dio.post<Map<String, dynamic>>(
      '/mobile-scan/flag-violation',
      data: formData,
      options: Options(contentType: 'multipart/form-data'),
    );
    return ViolationDetail.fromJson(resp.data!);
  }
}
