// Shared domain models for Smart Traffic AI Mobile.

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
    final rawItems = json['items'] as List<dynamic>? ?? [];
    return PaginatedResult(
      items: rawItems
          .map((e) => fromItem(e as Map<String, dynamic>))
          .toList(),
      total: json['total'] as int? ?? 0,
      page: json['page'] as int? ?? 1,
      pageSize: json['page_size'] as int? ?? 20,
      totalPages: json['total_pages'] as int? ?? 0,
    );
  }
}

class CameraRegionModel {
  const CameraRegionModel({
    required this.id,
    required this.name,
    required this.regionType,
    required this.isActive,
  });

  final String id;
  final String name;
  final String regionType;
  final bool isActive;

  factory CameraRegionModel.fromJson(Map<String, dynamic> json) {
    return CameraRegionModel(
      id: json['id'] as String,
      name: json['name'] as String,
      regionType: json['region_type'] as String,
      isActive: json['is_active'] as bool? ?? true,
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
    this.lastError,
    this.regions = const [],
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
  final String? lastError;
  final List<CameraRegionModel> regions;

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
      lastError: json['last_error'] as String?,
      regions: (json['regions'] as List<dynamic>? ?? [])
          .map((e) => CameraRegionModel.fromJson(e as Map<String, dynamic>))
          .toList(),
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
    this.videoClipPath,
  });

  final String id;
  final String violationId;
  final String originalImagePath;
  final String checksum;
  final String modelVersion;
  final String? annotatedImagePath;
  final String? vehicleCropPath;
  final String? plateImagePath;
  final String? videoClipPath;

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
      videoClipPath: json['video_clip_path'] as String?,
    );
  }
}

class ViolationReviewItem {
  const ViolationReviewItem({
    required this.id,
    required this.action,
    required this.newStatus,
    required this.reviewedAt,
    this.reviewerName,
    this.remarks,
  });

  final String id;
  final String action;
  final String newStatus;
  final DateTime reviewedAt;
  final String? reviewerName;
  final String? remarks;

  factory ViolationReviewItem.fromJson(Map<String, dynamic> json) {
    return ViolationReviewItem(
      id: json['id'] as String,
      action: json['action'] as String,
      newStatus: json['new_status'] as String,
      reviewedAt: DateTime.parse(json['reviewed_at'] as String),
      reviewerName: json['reviewer_name'] as String?,
      remarks: json['remarks'] as String?,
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
    this.reviews = const [],
  });

  final EvidenceModel? evidence;
  final List<ViolationReviewItem> reviews;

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
      reviews: (json['reviews'] as List<dynamic>? ?? [])
          .map((e) => ViolationReviewItem.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class VehicleModel {
  const VehicleModel({
    required this.id,
    required this.vehicleType,
    required this.totalDetections,
    required this.lastDetectedAt,
    this.registrationNumber,
    this.hasPhoto = false,
  });

  final String id;
  final String vehicleType;
  final int totalDetections;
  final DateTime lastDetectedAt;
  final String? registrationNumber;
  final bool hasPhoto;

  factory VehicleModel.fromJson(Map<String, dynamic> json) {
    return VehicleModel(
      id: json['id'] as String,
      vehicleType: json['vehicle_type'] as String,
      totalDetections: json['total_detections'] as int? ?? 1,
      lastDetectedAt: DateTime.parse(json['last_detected_at'] as String),
      registrationNumber: json['registration_number'] as String?,
      hasPhoto: json['has_photo'] as bool? ?? false,
    );
  }
}

class NotificationModel {
  const NotificationModel({
    required this.id,
    required this.title,
    required this.message,
    required this.severity,
    required this.isRead,
    required this.createdAt,
    this.violationId,
  });

  final String id;
  final String title;
  final String message;
  final String severity;
  final bool isRead;
  final DateTime createdAt;
  final String? violationId;

  factory NotificationModel.fromJson(Map<String, dynamic> json) {
    return NotificationModel(
      id: json['id'] as String,
      title: json['title'] as String,
      message: json['message'] as String,
      severity: json['severity'] as String? ?? 'info',
      isRead: json['is_read'] as bool? ?? false,
      createdAt: DateTime.parse(json['created_at'] as String),
      violationId: json['violation_id'] as String?,
    );
  }
}

class DashboardSummary {
  const DashboardSummary({
    required this.totalCameras,
    required this.activeCameras,
    required this.totalViolations,
    required this.pendingReviews,
    required this.approvedViolations,
    required this.rejectedViolations,
    required this.recentViolations,
  });

  final int totalCameras;
  final int activeCameras;
  final int totalViolations;
  final int pendingReviews;
  final int approvedViolations;
  final int rejectedViolations;
  final List<ViolationSummary> recentViolations;

  factory DashboardSummary.fromJson(Map<String, dynamic> json) {
    return DashboardSummary(
      totalCameras: json['total_cameras'] as int? ?? 0,
      activeCameras: json['active_cameras'] as int? ?? 0,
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

class NormalizedBox {
  const NormalizedBox({
    required this.x1,
    required this.y1,
    required this.x2,
    required this.y2,
  });

  final double x1;
  final double y1;
  final double x2;
  final double y2;

  factory NormalizedBox.fromJson(Map<String, dynamic> json) {
    return NormalizedBox(
      x1: (json['x1'] as num).toDouble(),
      y1: (json['y1'] as num).toDouble(),
      x2: (json['x2'] as num).toDouble(),
      y2: (json['y2'] as num).toDouble(),
    );
  }
}

class ScannedVehicleDetection {
  const ScannedVehicleDetection({
    required this.vehicleType,
    required this.confidence,
    required this.bboxNormalized,
    required this.rawOcrText,
    required this.normalizedPlate,
    required this.ocrConfidence,
    required this.needsManualReview,
    this.formatType = 'unrecognized',
    this.stateName,
    this.rtoOffice,
    this.plateColorScheme = 'unknown',
    this.plateVehicleCategory = 'unknown',
    this.savedVehicleId,
    this.photoSaved = false,
    this.riderCount = 0,
    this.tripleRidingDetected = false,
    this.autoViolationId,
    this.watchlistHit = false,
    this.watchlistCategory,
    this.watchlistReason,
    this.repeatOffender = false,
    this.pastViolationCount = 0,
    this.deduplicatedCooldown = false,
  });

  final String vehicleType;
  final double confidence;
  final NormalizedBox bboxNormalized;
  final String rawOcrText;
  final String normalizedPlate;
  final double ocrConfidence;
  final bool needsManualReview;
  final String formatType;
  final String? stateName;
  final String? rtoOffice;
  final String plateColorScheme;
  final String plateVehicleCategory;
  final String? savedVehicleId;
  final bool photoSaved;
  final int riderCount;
  final bool tripleRidingDetected;
  final String? autoViolationId;
  final bool watchlistHit;
  final String? watchlistCategory;
  final String? watchlistReason;
  final bool repeatOffender;
  final int pastViolationCount;
  final bool deduplicatedCooldown;

  factory ScannedVehicleDetection.fromJson(Map<String, dynamic> json) {
    return ScannedVehicleDetection(
      vehicleType: json['vehicle_type'] as String,
      confidence: (json['confidence'] as num).toDouble(),
      bboxNormalized: NormalizedBox.fromJson(
        json['bbox_normalized'] as Map<String, dynamic>,
      ),
      rawOcrText: json['raw_ocr_text'] as String? ?? '',
      normalizedPlate: json['normalized_plate'] as String? ?? '',
      ocrConfidence: (json['ocr_confidence'] as num?)?.toDouble() ?? 0.0,
      needsManualReview: json['needs_manual_review'] as bool? ?? true,
      formatType: json['format_type'] as String? ?? 'unrecognized',
      stateName: json['state_name'] as String?,
      rtoOffice: json['rto_office'] as String?,
      plateColorScheme: json['plate_color_scheme'] as String? ?? 'unknown',
      plateVehicleCategory:
          json['plate_vehicle_category'] as String? ?? 'unknown',
      savedVehicleId: json['saved_vehicle_id'] as String?,
      photoSaved: json['photo_saved'] as bool? ?? false,
      riderCount: json['rider_count'] as int? ?? 0,
      tripleRidingDetected: json['triple_riding_detected'] as bool? ?? false,
      autoViolationId: json['auto_violation_id'] as String?,
      watchlistHit: json['watchlist_hit'] as bool? ?? false,
      watchlistCategory: json['watchlist_category'] as String?,
      watchlistReason: json['watchlist_reason'] as String?,
      repeatOffender: json['repeat_offender'] as bool? ?? false,
      pastViolationCount: json['past_violation_count'] as int? ?? 0,
      deduplicatedCooldown: json['deduplicated_cooldown'] as bool? ?? false,
    );
  }
}

class MobileFrameScanResponse {
  const MobileFrameScanResponse({
    required this.cameraId,
    required this.frameWidth,
    required this.frameHeight,
    required this.inferenceDevice,
    required this.inferenceMs,
    required this.vehicleCount,
    required this.detections,
    required this.summaryMessage,
  });

  final String cameraId;
  final int frameWidth;
  final int frameHeight;
  final String inferenceDevice;
  final double inferenceMs;
  final int vehicleCount;
  final List<ScannedVehicleDetection> detections;
  final String summaryMessage;

  factory MobileFrameScanResponse.fromJson(Map<String, dynamic> json) {
    return MobileFrameScanResponse(
      cameraId: json['camera_id'] as String,
      frameWidth: json['frame_width'] as int? ?? 0,
      frameHeight: json['frame_height'] as int? ?? 0,
      inferenceDevice: json['inference_device'] as String? ?? 'cpu',
      inferenceMs: (json['inference_ms'] as num?)?.toDouble() ?? 0.0,
      vehicleCount: json['vehicle_count'] as int? ?? 0,
      detections: (json['detections'] as List<dynamic>? ?? [])
          .map(
            (e) => ScannedVehicleDetection.fromJson(e as Map<String, dynamic>),
          )
          .toList(),
      summaryMessage: json['summary_message'] as String? ?? '',
    );
  }
}
