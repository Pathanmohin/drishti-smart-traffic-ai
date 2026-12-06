import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/app_theme.dart';
import '../../../providers/auth_provider.dart';
import '../../../providers/traffic_providers.dart';

/// Lists connected CCTV cameras and status badges.
class CameraListScreen extends ConsumerWidget {
  const CameraListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final camerasAsync = ref.watch(camerasProvider);

    return RefreshIndicator(
      onRefresh: () => ref.refresh(camerasProvider.future),
      child: camerasAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (err, _) => Center(child: Text('Error loading cameras: $err')),
        data: (cameras) {
          if (cameras.isEmpty) {
            return ListView(
              children: const [
                SizedBox(height: 120),
                Center(child: Text('No traffic cameras registered yet.')),
              ],
            );
          }
          return ListView.builder(
            padding: const EdgeInsets.all(16),
            itemCount: cameras.length,
            itemBuilder: (context, idx) {
              final cam = cameras[idx];
              final isOnline = cam.status == 'active';
              return Card(
                margin: const EdgeInsets.only(bottom: 12),
                child: ListTile(
                  contentPadding: const EdgeInsets.all(14),
                  leading: CircleAvatar(
                    backgroundColor: isOnline
                        ? const Color(0xFFDCFCE7)
                        : const Color(0xFFF1F5F9),
                    child: Icon(
                      Icons.videocam_rounded,
                      color: isOnline
                          ? AppTheme.successGreen
                          : const Color(0xFF64748B),
                    ),
                  ),
                  title: Text(
                    '${cam.code} — ${cam.name}',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  subtitle: Text('${cam.location}\nStatus: ${cam.status.toUpperCase()}'),
                  isThreeLine: true,
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push('/cameras/${cam.id}'),
                ),
              );
            },
          );
        },
      ),
    );
  }
}

/// Camera details, ROI regions, and stream connection test screen.
class CameraDetailScreen extends ConsumerStatefulWidget {
  const CameraDetailScreen({super.key, required this.cameraId});

  final String cameraId;

  @override
  ConsumerState<CameraDetailScreen> createState() => _CameraDetailScreenState();
}

class _CameraDetailScreenState extends ConsumerState<CameraDetailScreen> {
  bool _testing = false;
  String? _probeMessage;

  Future<void> _testConnection() async {
    setState(() {
      _testing = true;
      _probeMessage = null;
    });
    try {
      final res = await ref
          .read(trafficRepositoryProvider)
          .testCameraConnection(widget.cameraId);
      setState(() {
        _probeMessage =
            '${res['reachable'] == true ? "Reachable" : "Unreachable"}: ${res['message']}';
      });
      ref.invalidate(cameraDetailProvider(widget.cameraId));
      ref.invalidate(camerasProvider);
    } catch (e) {
      setState(() {
        _probeMessage = 'Probe failed: $e';
      });
    } finally {
      if (mounted) setState(() => _testing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final camAsync = ref.watch(cameraDetailProvider(widget.cameraId));
    final canControl =
        ref.watch(authProvider).valueOrNull?.hasPermission('cameras:control') ??
            false;

    return Scaffold(
      appBar: AppBar(title: const Text('Camera Details')),
      body: camAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (err, _) => Center(child: Text('Failed to load camera: $err')),
        data: (cam) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      cam.name,
                      style: Theme.of(context).textTheme.titleLarge?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                    ),
                    const SizedBox(height: 6),
                    Text('Code: ${cam.code}'),
                    Text('Location: ${cam.location}'),
                    Text('Status: ${cam.status.toUpperCase()}'),
                    Text(
                      'Resolution: ${cam.resolutionWidth}x${cam.resolutionHeight} @ ${cam.fpsTarget} FPS',
                    ),
                    if (cam.streamSourceMasked != null)
                      Text('Source: ${cam.streamSourceMasked}'),
                    if (cam.lastError != null)
                      Text(
                        'Last Error: ${cam.lastError}',
                        style: const TextStyle(color: AppTheme.dangerRed),
                      ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            if (canControl)
              FilledButton.icon(
                onPressed: _testing ? null : _testConnection,
                icon: const Icon(Icons.network_check_rounded),
                label: Text(_testing ? 'Testing Stream...' : 'Test Connection'),
              ),
            if (_probeMessage != null) ...[
              const SizedBox(height: 10),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Text(_probeMessage!),
                ),
              ),
            ],
            const SizedBox(height: 16),
            Text(
              'Configured Regions (${cam.regions.length})',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
            ),
            const SizedBox(height: 8),
            ...cam.regions.map(
              (r) => Card(
                child: ListTile(
                  leading: const Icon(Icons.crop_free_rounded),
                  title: Text(r.name),
                  subtitle: Text(r.regionType),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
