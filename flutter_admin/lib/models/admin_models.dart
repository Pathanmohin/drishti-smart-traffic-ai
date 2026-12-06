/// Domain models for Smart Traffic AI Web Admin Dashboard.

class PaginatedResult<T> {
  const PaginatedResult({
    required this.items,
    required this.total,
    required this.page,
    required this.pageSize,
    required this.totalPages,
  });

  final List<T> items;
  final int total;
  final int page;
  final int pageSize;
  final int totalPages;

  factory PaginatedResult.fromJson(
    Map<String, dynamic> json,
    T Function(Map<String, dynamic>) fromItem,
  ) {
    final raw = json['items'] as List<dynamic>? ?? [];
    return PaginatedResult(
      items: raw.map((e) => fromItem(e as Map<String, dynamic>)).toList(),
      total: json['total'] as int? ?? 0,
      page: json['page'] as int? ?? 1,
      pageSize: json['page_size'] as int? ?? 20,
      totalPages: json['total_pages'] as int? ?? 0,
    );
  }
}

class CameraModel {
  const CameraModel({
    required this.id,
    required this.code,
    required this.name,
    required this.location,
    required this.city,
    required this.sourceType,
    required this.status,
    required this.fpsTarget,
    required this.resolutionWidth,
    required this.resolutionHeight,
    required this.isActive,
    this.streamSourceMasked,
    this.cameraBrand,
    this.lastError,
  });

  final String id;
  final String code;
  final String name;
  final String location;
  final String city;
  final String sourceType;
  final String status;
  final int fpsTarget;
  final int resolutionWidth;
  final int resolutionHeight;
  final bool isActive;
  final String? streamSourceMasked;
  final String? cameraBrand;
  final String? lastError;

  factory CameraModel.fromJson(Map<String, dynamic> json) {
    return CameraModel(
      id: json['id'] as String,
      code: json['code'] as String,
      name: json['name'] as String,
      location: json['location'] as String,
      city: json['city'] as String? ?? 'Jaipur',
      sourceType: json['source_type'] as String? ?? 'rtsp',
      status: json['status'] as String? ?? 'inactive',
      fpsTarget: json['fps_target'] as int? ?? 5,
      resolutionWidth: json['resolution_width'] as int? ?? 1280,
      resolutionHeight: json['resolution_height'] as int? ?? 720,
      isActive: json['is_active'] as bool? ?? true,
      streamSourceMasked: json['stream_source_masked'] as String?,
      cameraBrand: json['camera_brand'] as String?,
      lastError: json['last_error'] as String?,
    );
  }
}

class ViolationSummary {
  const ViolationSummary({
    required this.id,
    required this.referenceCode,
    required this.cameraId,
    required this.violationType,
    required this.detectedAt,
    required this.confidence,
    required this.reviewStatus,
    required this.challanStatus,
    this.cameraName,
    this.cameraLocation,
    this.registrationNumber,
    this.vehicleType,
    this.evidenceId,
    this.signalState,
  });

  final String id;
  final String referenceCode;
  final String cameraId;
  final String violationType;
  final DateTime detectedAt;
  final double confidence;
  final String reviewStatus;
  final String challanStatus;
  final String? cameraName;
  final String? cameraLocation;
  final String? registrationNumber;
  final String? vehicleType;
  final String? evidenceId;
  final String? signalState;

  factory ViolationSummary.fromJson(Map<String, dynamic> json) {
    return ViolationSummary(
      id: json['id'] as String,
      referenceCode: json['reference_code'] as String,
      cameraId: json['camera_id'] as String,
      violationType: json['violation_type'] as String,
      detectedAt: DateTime.parse(json['detected_at'] as String),
      confidence: (json['confidence'] as num).toDouble(),
      reviewStatus: json['review_status'] as String,
      challanStatus: json['challan_status'] as String,
      cameraName: json['camera_name'] as String?,
      cameraLocation: json['camera_location'] as String?,
      registrationNumber: json['registration_number'] as String?,
      vehicleType: json['vehicle_type'] as String?,
      evidenceId: json['evidence_id'] as String?,
      signalState: json['signal_state'] as String?,
    );
  }
}

class EvidenceModel {
  const EvidenceModel({
    required this.id,
    required this.violationId,
    required this.originalImagePath,
    required this.checksum,
    required this.modelVersion,
    this.annotatedImagePath,
    this.vehicleCropPath,
    this.plateImagePath,
  });

  final String id;
  final String violationId;
  final String originalImagePath;
  final String checksum;
  final String modelVersion;
  final String? annotatedImagePath;
  final String? vehicleCropPath;
  final String? plateImagePath;

  factory EvidenceModel.fromJson(Map<String, dynamic> json) {
    return EvidenceModel(
      id: json['id'] as String,
      violationId: json['violation_id'] as String,
      originalImagePath: json['original_image_path'] as String,
      checksum: json['checksum'] as String,
      modelVersion: json['model_version'] as String,
      annotatedImagePath: json['annotated_image_path'] as String?,
      vehicleCropPath: json['vehicle_crop_path'] as String?,
      plateImagePath: json['plate_image_path'] as String?,
    );
  }
}

class ViolationDetail extends ViolationSummary {
  const ViolationDetail({
    required super.id,
    required super.referenceCode,
    required super.cameraId,
    required super.violationType,
    required super.detectedAt,
    required super.confidence,
    required super.reviewStatus,
    required super.challanStatus,
    super.cameraName,
    super.cameraLocation,
    super.registrationNumber,
    super.vehicleType,
    super.evidenceId,
    super.signalState,
    this.evidence,
    this.metadataJson = const {},
  });

  final EvidenceModel? evidence;
  final Map<String, dynamic> metadataJson;

  factory ViolationDetail.fromJson(Map<String, dynamic> json) {
    final base = ViolationSummary.fromJson(json);
    return ViolationDetail(
      id: base.id,
      referenceCode: base.referenceCode,
      cameraId: base.cameraId,
      violationType: base.violationType,
      detectedAt: base.detectedAt,
      confidence: base.confidence,
      reviewStatus: base.reviewStatus,
      challanStatus: base.challanStatus,
      cameraName: base.cameraName,
      cameraLocation: base.cameraLocation,
      registrationNumber: base.registrationNumber,
      vehicleType: base.vehicleType,
      evidenceId: base.evidenceId,
      signalState: base.signalState,
      evidence: json['evidence'] != null
          ? EvidenceModel.fromJson(json['evidence'] as Map<String, dynamic>)
          : null,
      metadataJson: Map<String, dynamic>.from(
        json['metadata_json'] as Map? ?? {},
      ),
    );
  }
}

class DashboardSummary {
  const DashboardSummary({
    required this.totalCameras,
    required this.activeCameras,
    required this.inactiveCameras,
    required this.totalVehiclesDetected,
    required this.totalViolations,
    required this.pendingReviews,
    required this.approvedViolations,
    required this.rejectedViolations,
    required this.recentViolations,
  });

  final int totalCameras;
  final int activeCameras;
  final int inactiveCameras;
  final int totalVehiclesDetected;
  final int totalViolations;
  final int pendingReviews;
  final int approvedViolations;
  final int rejectedViolations;
  final List<ViolationSummary> recentViolations;

  factory DashboardSummary.fromJson(Map<String, dynamic> json) {
    return DashboardSummary(
      totalCameras: json['total_cameras'] as int? ?? 0,
      activeCameras: json['active_cameras'] as int? ?? 0,
      inactiveCameras: json['inactive_cameras'] as int? ?? 0,
      totalVehiclesDetected: json['total_vehicles_detected'] as int? ?? 0,
      totalViolations: json['total_violations'] as int? ?? 0,
      pendingReviews: json['pending_reviews'] as int? ?? 0,
      approvedViolations: json['approved_violations'] as int? ?? 0,
      rejectedViolations: json['rejected_violations'] as int? ?? 0,
      recentViolations: (json['recent_violations'] as List<dynamic>? ?? [])
          .map((e) => ViolationSummary.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class DailyTrendPoint {
  const DailyTrendPoint({required this.date, required this.total});
  final String date;
  final int total;

  factory DailyTrendPoint.fromJson(Map<String, dynamic> json) {
    return DailyTrendPoint(
      date: json['date'] as String,
      total: json['total'] as int? ?? 0,
    );
  }
}

class DashboardTrends {
  const DashboardTrends({
    required this.dailySeries,
    required this.categoryTotals,
  });

  final List<DailyTrendPoint> dailySeries;
  final Map<String, int> categoryTotals;

  factory DashboardTrends.fromJson(Map<String, dynamic> json) {
    final rawCats = json['category_totals'] as Map<String, dynamic>? ?? {};
    return DashboardTrends(
      dailySeries: (json['daily_series'] as List<dynamic>? ?? [])
          .map((e) => DailyTrendPoint.fromJson(e as Map<String, dynamic>))
          .toList(),
      categoryTotals: rawCats.map((k, v) => MapEntry(k, (v as num).toInt())),
    );
  }
}

class VehicleModel {
  const VehicleModel({
    required this.id,
    required this.vehicleType,
    required this.totalDetections,
    required this.firstDetectedAt,
    required this.lastDetectedAt,
    this.registrationNumber,
    this.latestPlateId,
    this.hasPhoto = false,
  });

  final String id;
  final String vehicleType;
  final int totalDetections;
  final DateTime firstDetectedAt;
  final DateTime lastDetectedAt;
  final String? registrationNumber;
  final String? latestPlateId;
  final bool hasPhoto;

  factory VehicleModel.fromJson(Map<String, dynamic> json) {
    return VehicleModel(
      id: json['id'] as String,
      vehicleType: json['vehicle_type'] as String,
      totalDetections: json['total_detections'] as int? ?? 1,
      firstDetectedAt: DateTime.parse(json['first_detected_at'] as String),
      lastDetectedAt: DateTime.parse(json['last_detected_at'] as String),
      registrationNumber: json['registration_number'] as String?,
      latestPlateId: json['latest_plate_id'] as String?,
      hasPhoto: json['has_photo'] as bool? ?? false,
    );
  }
}

class VehiclePlateModel {
  const VehiclePlateModel({
    required this.id,
    required this.cameraId,
    required this.rawOcrText,
    required this.normalizedPlate,
    required this.ocrConfidence,
    required this.needsManualReview,
    required this.ocrEngine,
    required this.detectedAt,
    this.plateImagePath,
    this.hasPhoto = false,
  });

  final String id;
  final String cameraId;
  final String rawOcrText;
  final String normalizedPlate;
  final double ocrConfidence;
  final bool needsManualReview;
  final String ocrEngine;
  final DateTime detectedAt;
  final String? plateImagePath;
  final bool hasPhoto;

  factory VehiclePlateModel.fromJson(Map<String, dynamic> json) {
    return VehiclePlateModel(
      id: json['id'] as String,
      cameraId: json['camera_id'] as String,
      rawOcrText: json['raw_ocr_text'] as String? ?? '',
      normalizedPlate: json['normalized_plate'] as String? ?? '',
      ocrConfidence: (json['ocr_confidence'] as num?)?.toDouble() ?? 0.0,
      needsManualReview: json['needs_manual_review'] as bool? ?? false,
      ocrEngine: json['ocr_engine'] as String? ?? 'rapidocr',
      detectedAt: DateTime.parse(json['detected_at'] as String),
      plateImagePath: json['plate_image_path'] as String?,
      hasPhoto: json['has_photo'] as bool? ?? false,
    );
  }
}

class VehicleDetailModel extends VehicleModel {
  const VehicleDetailModel({
    required super.id,
    required super.vehicleType,
    required super.totalDetections,
    required super.firstDetectedAt,
    required super.lastDetectedAt,
    super.registrationNumber,
    super.latestPlateId,
    super.hasPhoto,
    this.plates = const [],
  });

  final List<VehiclePlateModel> plates;

  factory VehicleDetailModel.fromJson(Map<String, dynamic> json) {
    final base = VehicleModel.fromJson(json);
    final rawPlates = json['plates'] as List<dynamic>? ?? [];
    return VehicleDetailModel(
      id: base.id,
      vehicleType: base.vehicleType,
      totalDetections: base.totalDetections,
      firstDetectedAt: base.firstDetectedAt,
      lastDetectedAt: base.lastDetectedAt,
      registrationNumber: base.registrationNumber,
      latestPlateId: base.latestPlateId,
      hasPhoto: base.hasPhoto,
      plates: rawPlates
          .map((e) => VehiclePlateModel.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class OfficerSummary {
  const OfficerSummary({
    required this.id,
    required this.email,
    required this.fullName,
    required this.isActive,
    required this.roles,
    this.badgeNumber,
    this.designation,
  });

  final String id;
  final String email;
  final String fullName;
  final bool isActive;
  final List<String> roles;
  final String? badgeNumber;
  final String? designation;

  factory OfficerSummary.fromJson(Map<String, dynamic> json) {
    return OfficerSummary(
      id: json['id'] as String,
      email: json['email'] as String,
      fullName: json['full_name'] as String,
      isActive: json['is_active'] as bool? ?? true,
      roles: (json['roles'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      badgeNumber: json['badge_number'] as String?,
      designation: json['designation'] as String?,
    );
  }
}

class ReportSummary {
  const ReportSummary({
    required this.periodLabel,
    required this.totalViolations,
    required this.approvedCount,
    required this.rejectedCount,
    required this.pendingCount,
    required this.byViolationType,
  });

  final String periodLabel;
  final int totalViolations;
  final int approvedCount;
  final int rejectedCount;
  final int pendingCount;
  final Map<String, int> byViolationType;

  factory ReportSummary.fromJson(Map<String, dynamic> json) {
    final rawTypes = json['by_violation_type'] as Map<String, dynamic>? ?? {};
    return ReportSummary(
      periodLabel: json['period_label'] as String,
      totalViolations: json['total_violations'] as int? ?? 0,
      approvedCount: json['approved_count'] as int? ?? 0,
      rejectedCount: json['rejected_count'] as int? ?? 0,
      pendingCount: json['pending_count'] as int? ?? 0,
      byViolationType: rawTypes.map((k, v) => MapEntry(k, (v as num).toInt())),
    );
  }
}

class AuditLogItem {
  const AuditLogItem({
    required this.id,
    required this.action,
    required this.resourceType,
    required this.status,
    required this.createdAt,
    this.actorEmail,
    this.resourceId,
  });

  final String id;
  final String action;
  final String resourceType;
  final String status;
  final DateTime createdAt;
  final String? actorEmail;
  final String? resourceId;

  factory AuditLogItem.fromJson(Map<String, dynamic> json) {
    return AuditLogItem(
      id: json['id'] as String,
      action: json['action'] as String,
      resourceType: json['resource_type'] as String,
      status: json['status'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
      actorEmail: json['actor_email'] as String?,
      resourceId: json['resource_id'] as String?,
    );
  }
}

class SystemSettingItem {
  const SystemSettingItem({
    required this.id,
    required this.key,
    required this.value,
    required this.category,
    this.description,
  });

  final String id;
  final String key;
  final Map<String, dynamic> value;
  final String category;
  final String? description;

  factory SystemSettingItem.fromJson(Map<String, dynamic> json) {
    return SystemSettingItem(
      id: json['id'] as String,
      key: json['key'] as String,
      value: Map<String, dynamic>.from(json['value'] as Map? ?? {}),
      category: json['category'] as String,
      description: json['description'] as String?,
    );
  }
}

class WatchlistEntryModel {
  const WatchlistEntryModel({
    required this.id,
    required this.registrationNumber,
    required this.category,
    required this.reason,
    required this.severity,
    required this.hitCount,
    required this.createdAt,
    this.addedByEmail,
    this.lastHitAt,
  });

  final String id;
  final String registrationNumber;
  final String category;
  final String reason;
  final String severity;
  final int hitCount;
  final DateTime createdAt;
  final String? addedByEmail;
  final DateTime? lastHitAt;

  factory WatchlistEntryModel.fromJson(Map<String, dynamic> json) {
    return WatchlistEntryModel(
      id: json['id'] as String,
      registrationNumber: json['registration_number'] as String,
      category: json['category'] as String,
      reason: json['reason'] as String,
      severity: json['severity'] as String? ?? 'critical',
      hitCount: json['hit_count'] as int? ?? 0,
      createdAt: DateTime.parse(json['created_at'] as String),
      addedByEmail: json['added_by_email'] as String?,
      lastHitAt: json['last_hit_at'] != null
          ? DateTime.parse(json['last_hit_at'] as String)
          : null,
    );
  }
}

class VideoFrameEventModel {
  const VideoFrameEventModel({
    required this.timestampSec,
    required this.vehicleType,
    required this.confidence,
    required this.normalizedPlate,
    required this.tripleRidingDetected,
    this.rtoOffice,
    this.savedVehicleId,
  });

  final double timestampSec;
  final String vehicleType;
  final double confidence;
  final String normalizedPlate;
  final bool tripleRidingDetected;
  final String? rtoOffice;
  final String? savedVehicleId;

  factory VideoFrameEventModel.fromJson(Map<String, dynamic> json) {
    return VideoFrameEventModel(
      timestampSec: (json['timestamp_sec'] as num).toDouble(),
      vehicleType: json['vehicle_type'] as String,
      confidence: (json['confidence'] as num).toDouble(),
      normalizedPlate: json['normalized_plate'] as String? ?? '',
      tripleRidingDetected: json['triple_riding_detected'] as bool? ?? false,
      rtoOffice: json['rto_office'] as String?,
      savedVehicleId: json['saved_vehicle_id'] as String?,
    );
  }
}

class VideoAnalyzeResultModel {
  const VideoAnalyzeResultModel({
    required this.cameraId,
    required this.filename,
    required this.durationSeconds,
    required this.sampledFrames,
    required this.inferenceMs,
    required this.totalVehiclesDetected,
    required this.uniquePlates,
    required this.tripleRidingCount,
    required this.events,
    required this.summaryMessage,
  });

  final String cameraId;
  final String filename;
  final double durationSeconds;
  final int sampledFrames;
  final double inferenceMs;
  final int totalVehiclesDetected;
  final List<String> uniquePlates;
  final int tripleRidingCount;
  final List<VideoFrameEventModel> events;
  final String summaryMessage;

  factory VideoAnalyzeResultModel.fromJson(Map<String, dynamic> json) {
    return VideoAnalyzeResultModel(
      cameraId: json['camera_id'] as String,
      filename: json['filename'] as String,
      durationSeconds: (json['duration_seconds'] as num?)?.toDouble() ?? 0.0,
      sampledFrames: json['sampled_frames'] as int? ?? 0,
      inferenceMs: (json['inference_ms'] as num?)?.toDouble() ?? 0.0,
      totalVehiclesDetected: json['total_vehicles_detected'] as int? ?? 0,
      uniquePlates: (json['unique_plates'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      tripleRidingCount: json['triple_riding_count'] as int? ?? 0,
      events: (json['events'] as List<dynamic>? ?? [])
          .map((e) => VideoFrameEventModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      summaryMessage: json['summary_message'] as String? ?? '',
    );
  }
}

class StorageStatsModel {
  const StorageStatsModel({
    required this.evidenceFiles,
    required this.vehicleCaptureFiles,
    required this.totalMb,
    required this.vehicleCapturesMb,
    required this.retentionDaysDefault,
  });

  final int evidenceFiles;
  final int vehicleCaptureFiles;
  final double totalMb;
  final double vehicleCapturesMb;
  final int retentionDaysDefault;

  factory StorageStatsModel.fromJson(Map<String, dynamic> json) {
    return StorageStatsModel(
      evidenceFiles: json['evidence_files'] as int? ?? 0,
      vehicleCaptureFiles: json['vehicle_capture_files'] as int? ?? 0,
      totalMb: (json['total_mb'] as num?)?.toDouble() ?? 0.0,
      vehicleCapturesMb: (json['vehicle_captures_mb'] as num?)?.toDouble() ?? 0.0,
      retentionDaysDefault: json['retention_days_default'] as int? ?? 30,
    );
  }
}

class PublicChallanModel {
  const PublicChallanModel({
    required this.referenceCode,
    required this.registrationNumber,
    required this.violationType,
    required this.detectedAt,
    required this.reviewStatus,
    required this.challanStatus,
    required this.fineAmountInr,
    this.cameraLocation,
    this.appealStatus,
    this.evidenceChecksumPrefix,
  });

  final String referenceCode;
  final String registrationNumber;
  final String violationType;
  final DateTime detectedAt;
  final String reviewStatus;
  final String challanStatus;
  final int fineAmountInr;
  final String? cameraLocation;
  final String? appealStatus;
  final String? evidenceChecksumPrefix;

  factory PublicChallanModel.fromJson(Map<String, dynamic> json) {
    return PublicChallanModel(
      referenceCode: json['reference_code'] as String,
      registrationNumber: json['registration_number'] as String,
      violationType: json['violation_type'] as String,
      detectedAt: DateTime.parse(json['detected_at'] as String),
      reviewStatus: json['review_status'] as String,
      challanStatus: json['challan_status'] as String,
      fineAmountInr: json['fine_amount_inr'] as int? ?? 500,
      cameraLocation: json['camera_location'] as String?,
      appealStatus: json['appeal_status'] as String?,
      evidenceChecksumPrefix: json['evidence_checksum_prefix'] as String?,
    );
  }
}
