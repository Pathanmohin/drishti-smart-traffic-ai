import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../providers/admin_providers.dart';

/// Control room camera & live mobile scanner grid showing real-time annotated frames.
class LiveMonitoringScreen extends ConsumerStatefulWidget {
  const LiveMonitoringScreen({super.key});

  @override
  ConsumerState<LiveMonitoringScreen> createState() =>
      _LiveMonitoringScreenState();
}

class _LiveMonitoringScreenState extends ConsumerState<LiveMonitoringScreen> {
  Timer? _pollTimer;
  bool _autoRefresh = true;
  final Map<String, Uint8List> _liveFrames = {};
  Map<String, Map<String, dynamic>> _latestTelemetry = {};

  @override
  void initState() {
    super.initState();
    _refreshLiveFeeds();
    _startTimer();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    super.dispose();
  }

  void _startTimer() {
    _pollTimer?.cancel();
    if (!_autoRefresh) return;
    _pollTimer = Timer.periodic(
      const Duration(milliseconds: 1500),
      (_) => _refreshLiveFeeds(),
    );
  }

  Future<void> _refreshLiveFeeds() async {
    try {
      final repo = ref.read(adminRepositoryProvider);
      final feeds = await repo.listLatestMobileScans();
      final nextTelemetry = <String, Map<String, dynamic>>{};
      for (final f in feeds) {
        final camId = f['camera_id'] as String?;
        if (camId != null) {
          nextTelemetry[camId] = f;
          final bytes = await repo.fetchCameraLiveFrame(camId);
          if (bytes != null) {
            _liveFrames[camId] = bytes;
          }
        }
      }
      if (mounted) {
        setState(() => _latestTelemetry = nextTelemetry);
        ref.invalidate(adminCamerasProvider);
      }
    } catch (_) {
      // Keep polling silently on transient network hiccups
    }
  }

  @override
  Widget build(BuildContext context) {
    final camerasAsync = ref.watch(adminCamerasProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            const Text(
              'Live Mobile & Camera Feeds',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
            ),
            const Spacer(),
            Row(
              children: [
                const Text('Live Auto-Refresh (1.5s)'),
                const SizedBox(width: 8),
                Switch(
                  value: _autoRefresh,
                  onChanged: (v) {
                    setState(() => _autoRefresh = v);
                    _startTimer();
                  },
                ),
              ],
            ),
            const SizedBox(width: 8),
            OutlinedButton.icon(
              onPressed: _refreshLiveFeeds,
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Refresh'),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Expanded(
          child: camerasAsync.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (err, _) =>
                Center(child: Text('Error loading camera grid: $err')),
            data: (cameras) {
              if (cameras.isEmpty) {
                return const Center(
                  child: Text(
                    'No cameras yet. Scan from your mobile app or add a camera under Cameras.',
                  ),
                );
              }
              return GridView.builder(
                gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                  maxCrossAxisExtent: 460,
                  childAspectRatio: 1.15,
                  crossAxisSpacing: 16,
                  mainAxisSpacing: 16,
                ),
                itemCount: cameras.length,
                itemBuilder: (context, idx) {
                  final cam = cameras[idx];
                  final active = cam.status == 'active';
                  final frameBytes = _liveFrames[cam.id];
                  final telemetry = _latestTelemetry[cam.id];
                  final detections =
                      (telemetry?['detections'] as List<dynamic>? ?? []);

                  return Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Icon(
                                Icons.circle,
                                size: 11,
                                color: active
                                    ? AdminTheme.successGreen
                                    : AdminTheme.dangerRed,
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  '${cam.code} • ${cam.name}',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                  ),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                              if (frameBytes != null)
                                const Chip(
                                  label: Text(
                                    'LIVE',
                                    style: TextStyle(
                                      fontSize: 10,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  visualDensity: VisualDensity.compact,
                                ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          Expanded(
                            child: Container(
                              width: double.infinity,
                              decoration: BoxDecoration(
                                color: const Color(0xFF0F172A),
                                borderRadius: BorderRadius.circular(8),
                              ),
                              clipBehavior: Clip.antiAlias,
                              child: frameBytes != null
                                  ? Image.memory(
                                      frameBytes,
                                      fit: BoxFit.contain,
                                      gaplessPlayback: true,
                                    )
                                  : Center(
                                      child: Column(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          const Icon(
                                            Icons.videocam_rounded,
                                            color: Colors.white54,
                                            size: 32,
                                          ),
                                          const SizedBox(height: 6),
                                          Text(
                                            '${cam.resolutionWidth}x${cam.resolutionHeight} • ${cam.fpsTarget} FPS',
                                            style: const TextStyle(
                                              color: Colors.white70,
                                              fontSize: 12,
                                            ),
                                          ),
                                          const Text(
                                            'Waiting for live frame...',
                                            style: TextStyle(
                                              color: Colors.white54,
                                              fontSize: 11,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                            ),
                          ),
                          const SizedBox(height: 8),
                          if (detections.isNotEmpty)
                            SizedBox(
                              height: 34,
                              child: ListView(
                                scrollDirection: Axis.horizontal,
                                children: detections.take(5).map((raw) {
                                  final d = raw as Map<String, dynamic>;
                                  final plate =
                                      (d['normalized_plate'] as String?) ?? '';
                                  final vtype =
                                      (d['vehicle_type'] as String?) ??
                                      'vehicle';
                                  final rto =
                                      (d['rto_office'] as String?) ?? '';
                                  final label = plate.isNotEmpty
                                      ? '$plate ($vtype)${rto.isNotEmpty ? " • $rto" : ""}'
                                      : vtype.toUpperCase();
                                  return Padding(
                                    padding: const EdgeInsets.only(right: 6),
                                    child: Chip(
                                      label: Text(
                                        label,
                                        style: const TextStyle(fontSize: 11),
                                      ),
                                      visualDensity: VisualDensity.compact,
                                    ),
                                  );
                                }).toList(),
                              ),
                            )
                          else
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    cam.location,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: Color(0xFF475569),
                                    ),
                                  ),
                                ),
                                TextButton(
                                  onPressed: () async {
                                    final res = await ref
                                        .read(adminRepositoryProvider)
                                        .testCameraConnection(cam.id);
                                    ref.invalidate(adminCamerasProvider);
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(
                                        context,
                                      ).showSnackBar(
                                        SnackBar(
                                          content: Text(
                                            '${cam.code}: ${res['message']}',
                                          ),
                                        ),
                                      );
                                    }
                                  },
                                  child: const Text('Probe'),
                                ),
                              ],
                            ),
                        ],
                      ),
                    ),
                  );
                },
              );
            },
          ),
        ),
      ],
    );
  }
}
