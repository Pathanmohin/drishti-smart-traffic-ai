import 'dart:async';

import 'package:camera/camera.dart';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../models/traffic_models.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/traffic_providers.dart';

class _QueuedFrame {
  const _QueuedFrame({required this.bytes, required this.cameraCode});
  final Uint8List bytes;
  final String cameraCode;
}

/// Field officer camera scanner with flash, zoom, watchlist alerts, offline queue & violation flagging.
class MobileScannerScreen extends ConsumerStatefulWidget {
  const MobileScannerScreen({super.key});

  @override
  ConsumerState<MobileScannerScreen> createState() =>
      _MobileScannerScreenState();
}

class _MobileScannerScreenState extends ConsumerState<MobileScannerScreen> {
  CameraController? _controller;
  bool _initializing = true;
  bool _scanning = false;
  bool _autoScan = false;
  bool _saveToDatabase = true;
  bool _flashOn = false;
  double _minZoom = 1.0;
  double _maxZoom = 1.0;
  double _zoom = 1.0;
  String? _cameraError;
  MobileFrameScanResponse? _lastResult;
  Uint8List? _lastFrameBytes;
  String? _alertBanner;
  Timer? _autoTimer;
  final List<_QueuedFrame> _offlineQueue = [];

  String get _officerCameraCode {
    final user = ref.read(authProvider).valueOrNull;
    final badge = user?.badgeNumber?.trim();
    if (badge != null && badge.isNotEmpty) {
      return 'MOB-${badge.toUpperCase()}';
    }
    final email = user?.email.split('@').first ?? 'UNIT1';
    final clean = email.replaceAll(RegExp(r'[^A-Za-z0-9]'), '').toUpperCase();
    return 'MOB-${clean.isEmpty ? "UNIT1" : clean.substring(0, clean.length.clamp(1, 8))}';
  }

  @override
  void initState() {
    super.initState();
    _initCamera();
  }

  @override
  void dispose() {
    _autoTimer?.cancel();
    _controller?.dispose();
    super.dispose();
  }

  Future<void> _initCamera() async {
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        setState(() {
          _cameraError = 'No camera found on this device.';
          _initializing = false;
        });
        return;
      }
      final backCam = cameras.firstWhere(
        (c) => c.lensDirection == CameraLensDirection.back,
        orElse: () => cameras.first,
      );
      final controller = CameraController(
        backCam,
        ResolutionPreset.medium,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.jpeg,
      );
      await controller.initialize();
      final minZ = await controller.getMinZoomLevel();
      final maxZ = await controller.getMaxZoomLevel();
      if (!mounted) {
        await controller.dispose();
        return;
      }
      setState(() {
        _controller = controller;
        _minZoom = minZ;
        _maxZoom = maxZ > minZ ? maxZ.clamp(minZ, 5.0) : minZ;
        _zoom = minZ;
        _initializing = false;
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _cameraError = 'Camera initialization failed: $e';
          _initializing = false;
        });
      }
    }
  }

  Future<void> _toggleFlash() async {
    final ctrl = _controller;
    if (ctrl == null || !ctrl.value.isInitialized) return;
    final next = !_flashOn;
    try {
      await ctrl.setFlashMode(next ? FlashMode.torch : FlashMode.off);
      if (mounted) setState(() => _flashOn = next);
    } catch (_) {}
  }

  Future<void> _setZoom(double val) async {
    final ctrl = _controller;
    if (ctrl == null || !ctrl.value.isInitialized) return;
    try {
      await ctrl.setZoomLevel(val);
      if (mounted) setState(() => _zoom = val);
    } catch (_) {}
  }

  void _evaluateScanAlerts(MobileFrameScanResponse res) {
    final wl = res.detections.where((d) => d.watchlistHit).toList();
    final tr = res.detections.where((d) => d.tripleRidingDetected).toList();
    if (wl.isNotEmpty) {
      HapticFeedback.heavyImpact();
      SystemSound.play(SystemSoundType.alert);
      _alertBanner =
          'HOTLIST HIT (${wl.first.watchlistCategory?.toUpperCase() ?? "ALERT"}): '
          '${wl.first.normalizedPlate} • ${wl.first.watchlistReason ?? ""}';
    } else if (tr.isNotEmpty) {
      HapticFeedback.mediumImpact();
      _alertBanner =
          'TRIPLE RIDING DETECTED (${tr.first.riderCount} riders) • Violation logged!';
    } else if (res.detections.any((d) => d.normalizedPlate.isNotEmpty)) {
      HapticFeedback.selectionClick();
      _alertBanner = null;
    } else {
      _alertBanner = null;
    }
  }

  Future<void> _captureAndScan() async {
    final ctrl = _controller;
    if (ctrl == null || !ctrl.value.isInitialized || _scanning) return;

    setState(() => _scanning = true);
    Uint8List? bytes;
    try {
      final xfile = await ctrl.takePicture();
      bytes = await xfile.readAsBytes();
      _lastFrameBytes = bytes;
      final result = await ref.read(trafficRepositoryProvider).scanCameraFrame(
            jpegBytes: bytes,
            saveRecords: _saveToDatabase,
            cameraCode: _officerCameraCode,
          );
      if (mounted) {
        setState(() {
          _lastResult = result;
          _evaluateScanAlerts(result);
        });
      }
    } on DioException catch (e) {
      final isNetErr = e.type == DioExceptionType.connectionTimeout ||
          e.type == DioExceptionType.connectionError ||
          e.type == DioExceptionType.receiveTimeout;
      if (isNetErr && !_autoScan && bytes != null && mounted) {
        setState(() {
          _offlineQueue.add(
            _QueuedFrame(bytes: bytes!, cameraCode: _officerCameraCode),
          );
        });
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Offline: frame queued (${_offlineQueue.length} pending sync).',
            ),
          ),
        );
      } else if (mounted && !_autoScan) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Scan error: $e')),
        );
      }
    } catch (e) {
      if (mounted && !_autoScan) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Scan error: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _scanning = false);
    }
  }

  Future<void> _syncOfflineQueue() async {
    if (_offlineQueue.isEmpty || _scanning) return;
    setState(() => _scanning = true);
    var synced = 0;
    try {
      while (_offlineQueue.isNotEmpty) {
        final item = _offlineQueue.first;
        await ref.read(trafficRepositoryProvider).scanCameraFrame(
              jpegBytes: item.bytes,
              saveRecords: true,
              cameraCode: item.cameraCode,
            );
        _offlineQueue.removeAt(0);
        synced++;
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Synced $synced queued capture(s).')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Synced $synced, remaining ${_offlineQueue.length}: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _scanning = false);
    }
  }

  Future<void> _openFlagViolationSheet() async {
    final ctrl = _controller;
    if (ctrl == null || !ctrl.value.isInitialized) return;
    Uint8List? bytes = _lastFrameBytes;
    if (bytes == null) {
      final xf = await ctrl.takePicture();
      bytes = await xf.readAsBytes();
    }
    if (!mounted) return;

    final detectedPlate = _lastResult?.detections
            .map((d) => d.normalizedPlate)
            .firstWhere((p) => p.isNotEmpty, orElse: () => '') ??
        '';
    final plateCtrl = TextEditingController(text: detectedPlate);
    final locCtrl = TextEditingController();
    final notesCtrl = TextEditingController();
    var vType = 'no_helmet';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Flag Field Violation'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                DropdownButtonFormField<String>(
                  initialValue: vType,
                  decoration: const InputDecoration(labelText: 'Violation Type'),
                  items: const [
                    DropdownMenuItem(value: 'no_helmet', child: Text('No Helmet')),
                    DropdownMenuItem(value: 'triple_riding', child: Text('Triple Riding')),
                    DropdownMenuItem(value: 'no_seatbelt', child: Text('No Seatbelt')),
                    DropdownMenuItem(value: 'red_light', child: Text('Red Light Jump')),
                    DropdownMenuItem(value: 'wrong_side', child: Text('Wrong-Side Driving')),
                    DropdownMenuItem(value: 'tampered_plate', child: Text('Tampered / Fancy Plate')),
                    DropdownMenuItem(value: 'illegal_parking', child: Text('Illegal Parking')),
                    DropdownMenuItem(value: 'other', child: Text('Other Offence')),
                  ],
                  onChanged: (v) => setLocal(() => vType = v ?? 'no_helmet'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: plateCtrl,
                  textCapitalization: TextCapitalization.characters,
                  decoration: const InputDecoration(
                    labelText: 'Vehicle Plate (Optional)',
                    hintText: 'RJ14AB1234',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: locCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Location / Chauraha',
                    hintText: 'e.g. MI Road, Jaipur',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: notesCtrl,
                  decoration: const InputDecoration(labelText: 'Officer Remarks'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Submit Violation'),
            ),
          ],
        ),
      ),
    );
    if (ok != true) return;

    final detail = await ref.read(trafficRepositoryProvider).flagViolation(
          jpegBytes: bytes,
          violationType: vType,
          cameraCode: _officerCameraCode,
          registrationNumber: plateCtrl.text,
          locationLabel: locCtrl.text,
          notes: notesCtrl.text,
        );
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Violation ${detail.referenceCode} logged with SHA-256 evidence!',
          ),
        ),
      );
    }
  }

  void _toggleAutoScan(bool enabled) {
    _autoTimer?.cancel();
    setState(() => _autoScan = enabled);
    if (enabled) {
      _autoTimer = Timer.periodic(const Duration(milliseconds: 2500), (_) {
        _captureAndScan();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text('Scanner ($_officerCameraCode)'),
        actions: [
          IconButton(
            tooltip: _flashOn ? 'Turn Flash Off' : 'Turn Flash On',
            icon: Icon(
              _flashOn ? Icons.flashlight_on_rounded : Icons.flashlight_off_rounded,
            ),
            onPressed: _controller != null ? _toggleFlash : null,
          ),
          Row(
            children: [
              const Text('Auto', style: TextStyle(fontSize: 13)),
              Switch(
                value: _autoScan,
                onChanged: _controller != null ? _toggleAutoScan : null,
              ),
            ],
          ),
        ],
      ),
      body: _initializing
          ? const Center(child: CircularProgressIndicator())
          : _cameraError != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.no_photography_outlined, size: 56),
                        const SizedBox(height: 12),
                        Text(_cameraError!, textAlign: TextAlign.center),
                      ],
                    ),
                  ),
                )
              : Column(
                  children: [
                    if (_alertBanner != null)
                      Container(
                        width: double.infinity,
                        color: AppTheme.dangerRed,
                        padding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 8,
                        ),
                        child: Text(
                          _alertBanner!,
                          style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w700,
                            fontSize: 12,
                          ),
                        ),
                      ),
                    Expanded(
                      flex: 3,
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          CameraPreview(_controller!),
                          if (_lastResult != null)
                            CustomPaint(
                              painter: _DetectionOverlayPainter(
                                detections: _lastResult!.detections,
                              ),
                            ),
                          if (_scanning)
                            const Positioned(
                              top: 12,
                              right: 12,
                              child: Chip(
                                avatar: SizedBox(
                                  width: 14,
                                  height: 14,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                ),
                                label: Text('Scanning...'),
                              ),
                            ),
                          if (_maxZoom > _minZoom)
                            Positioned(
                              left: 16,
                              right: 16,
                              bottom: 8,
                              child: Container(
                                decoration: BoxDecoration(
                                  color: Colors.black54,
                                  borderRadius: BorderRadius.circular(20),
                                ),
                                padding: const EdgeInsets.symmetric(horizontal: 12),
                                child: Row(
                                  children: [
                                    const Icon(
                                      Icons.zoom_in,
                                      color: Colors.white,
                                      size: 18,
                                    ),
                                    Expanded(
                                      child: Slider(
                                        value: _zoom,
                                        min: _minZoom,
                                        max: _maxZoom,
                                        onChanged: _setZoom,
                                      ),
                                    ),
                                    Text(
                                      '${_zoom.toStringAsFixed(1)}x',
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 12,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                    Expanded(
                      flex: 2,
                      child: Container(
                        color: Colors.white,
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    _lastResult?.summaryMessage ??
                                        'Point rear camera at a vehicle and tap Scan.',
                                    style: const TextStyle(fontWeight: FontWeight.w600),
                                  ),
                                ),
                                if (_lastResult != null)
                                  Text(
                                    '${_lastResult!.inferenceMs.toStringAsFixed(0)} ms (${_lastResult!.inferenceDevice.toUpperCase()})',
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: Color(0xFF64748B),
                                    ),
                                  ),
                              ],
                            ),
                            const SizedBox(height: 8),
                            Expanded(
                              child: _lastResult == null ||
                                      _lastResult!.detections.isEmpty
                                  ? const Center(
                                      child: Text(
                                        'Detected vehicles and number plates will appear here.',
                                        style: TextStyle(color: Color(0xFF64748B)),
                                      ),
                                    )
                                  : ListView.builder(
                                      itemCount: _lastResult!.detections.length,
                                      itemBuilder: (ctx, idx) {
                                        final d = _lastResult!.detections[idx];
                                        return ListTile(
                                          dense: true,
                                          contentPadding: EdgeInsets.zero,
                                          leading: Icon(
                                            d.watchlistHit || d.tripleRidingDetected
                                                ? Icons.warning_amber_rounded
                                                : Icons.directions_car_rounded,
                                            color: d.watchlistHit || d.tripleRidingDetected
                                                ? AppTheme.dangerRed
                                                : AppTheme.primaryNavy,
                                          ),
                                          title: Text(
                                            '${d.vehicleType.toUpperCase()} (${(d.confidence * 100).toStringAsFixed(0)}%)'
                                            '${d.tripleRidingDetected ? " • TRIPLE RIDING" : ""}'
                                            '${d.repeatOffender ? " • REPEAT (${d.pastViolationCount})" : ""}',
                                            style: const TextStyle(fontWeight: FontWeight.w600),
                                          ),
                                          subtitle: Text(
                                            d.normalizedPlate.isNotEmpty
                                                ? 'Plate: ${d.normalizedPlate} • OCR ${(d.ocrConfidence * 100).toStringAsFixed(0)}%'
                                                    '${d.photoSaved ? " • Photo Saved" : (d.deduplicatedCooldown ? " • Cooldown" : "")}'
                                                    '${d.stateName != null ? "\n${d.stateName}" : ""}'
                                                    '${d.rtoOffice != null ? " (${d.rtoOffice})" : ""}'
                                                    '${d.plateVehicleCategory != "unknown" ? " • ${d.plateVehicleCategory.toUpperCase()}" : ""}'
                                                : 'Plate not clearly visible',
                                          ),
                                          isThreeLine: d.stateName != null,
                                          trailing: d.watchlistHit
                                              ? const Chip(label: Text('HOTLIST'))
                                              : d.needsManualReview
                                                  ? const Chip(label: Text('Verify'))
                                                  : const Icon(
                                                      Icons.verified_rounded,
                                                      color: AppTheme.successGreen,
                                                    ),
                                        );
                                      },
                                    ),
                            ),
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 8,
                              runSpacing: 8,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: [
                                FilterChip(
                                  label: const Text('Save'),
                                  selected: _saveToDatabase,
                                  onSelected: (v) =>
                                      setState(() => _saveToDatabase = v),
                                ),
                                if (_offlineQueue.isNotEmpty)
                                  ActionChip(
                                    avatar: const Icon(Icons.cloud_upload_outlined, size: 16),
                                    label: Text('Sync (${_offlineQueue.length})'),
                                    onPressed: _syncOfflineQueue,
                                  ),
                                OutlinedButton.icon(
                                  onPressed: _scanning ? null : _openFlagViolationSheet,
                                  icon: const Icon(Icons.flag_outlined, size: 18),
                                  label: const Text('Flag'),
                                ),
                                FilledButton.icon(
                                  onPressed: _scanning ? null : _captureAndScan,
                                  icon: const Icon(Icons.camera_alt_rounded, size: 18),
                                  label: Text(
                                    _scanning ? 'Scanning...' : 'Scan Vehicle',
                                  ),
                                ),
                              ],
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

class _DetectionOverlayPainter extends CustomPainter {
  _DetectionOverlayPainter({required this.detections});

  final List<ScannedVehicleDetection> detections;

  @override
  void paint(Canvas canvas, Size size) {
    final boxPaint = Paint()
      ..color = const Color(0xFF22C55E)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.0;

    final bgPaint = Paint()..color = const Color(0xCC0F172A);

    for (final det in detections) {
      final rect = Rect.fromLTRB(
        det.bboxNormalized.x1 * size.width,
        det.bboxNormalized.y1 * size.height,
        det.bboxNormalized.x2 * size.width,
        det.bboxNormalized.y2 * size.height,
      );
      canvas.drawRect(rect, boxPaint);

      final label = det.normalizedPlate.isNotEmpty
          ? '${det.vehicleType.toUpperCase()} • ${det.normalizedPlate}'
          : '${det.vehicleType.toUpperCase()} ${(det.confidence * 100).toStringAsFixed(0)}%';

      final tp = TextPainter(
        text: TextSpan(
          text: label,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 12,
            fontWeight: FontWeight.w700,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();

      final labelTop = (rect.top - tp.height - 6).clamp(0.0, size.height);
      final labelRect = Rect.fromLTWH(
        rect.left,
        labelTop,
        tp.width + 10,
        tp.height + 6,
      );
      canvas.drawRect(labelRect, bgPaint);
      tp.paint(canvas, Offset(rect.left + 5, labelTop + 3));
    }
  }

  @override
  bool shouldRepaint(covariant _DetectionOverlayPainter oldDelegate) =>
      oldDelegate.detections != detections;
}
