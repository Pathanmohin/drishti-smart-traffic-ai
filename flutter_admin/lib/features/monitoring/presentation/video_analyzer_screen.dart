import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';
import '../../../shared/utils/browser_io.dart';

/// Upload recorded traffic or dashcam MP4/MOV clips for batch vehicle & ANPR analysis.
class VideoAnalyzerScreen extends ConsumerStatefulWidget {
  const VideoAnalyzerScreen({super.key});

  @override
  ConsumerState<VideoAnalyzerScreen> createState() =>
      _VideoAnalyzerScreenState();
}

class _VideoAnalyzerScreenState extends ConsumerState<VideoAnalyzerScreen> {
  bool _analyzing = false;
  bool _saveRecords = true;
  String? _error;
  VideoAnalyzeResultModel? _result;

  Future<void> _pickAndAnalyze() async {
    final picked = await pickVideoClipFile();
    if (picked == null) return;

    setState(() {
      _analyzing = true;
      _error = null;
    });
    try {
      final res = await ref.read(adminRepositoryProvider).analyzeTrafficVideo(
            bytes: picked.bytes,
            filename: picked.name,
            saveRecords: _saveRecords,
          );
      ref.invalidate(adminVehiclesProvider);
      if (mounted) {
        setState(() {
          _result = res;
          _analyzing = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = 'Video analysis failed: $e';
          _analyzing = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Row(
              children: [
                const Icon(
                  Icons.movie_filter_rounded,
                  size: 36,
                  color: AdminTheme.primaryIndigo,
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Dashcam & CCTV Video Clip Analyzer',
                        style: Theme.of(context)
                            .textTheme
                            .titleMedium
                            ?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      const Text(
                        'Upload MP4/MOV clips (~1 FPS sampled, auto-cleaned after scan) to extract vehicles, Indian plates, and triple-riding events.',
                        style: TextStyle(color: Color(0xFF64748B), fontSize: 13),
                      ),
                    ],
                  ),
                ),
                FilterChip(
                  label: const Text('Save Plates & Photos'),
                  selected: _saveRecords,
                  onSelected: _analyzing
                      ? null
                      : (v) => setState(() => _saveRecords = v),
                ),
                const SizedBox(width: 12),
                FilledButton.icon(
                  onPressed: _analyzing ? null : _pickAndAnalyze,
                  icon: _analyzing
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.upload_file_rounded),
                  label: Text(_analyzing ? 'Analyzing Clip...' : 'Upload Video Clip'),
                ),
              ],
            ),
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: 12),
          Card(
            color: const Color(0xFFFEE2E2),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Text(_error!, style: const TextStyle(color: AdminTheme.dangerRed)),
            ),
          ),
        ],
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: _result == null
                ? const Center(
                    child: Text(
                      'Upload a recorded MP4/MOV traffic video to generate a detection & ANPR timeline.',
                    ),
                  )
                : Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Wrap(
                          spacing: 10,
                          runSpacing: 8,
                          children: [
                            Chip(label: Text(_result!.filename)),
                            Chip(label: Text('${_result!.durationSeconds}s clip')),
                            Chip(label: Text('${_result!.sampledFrames} frames')),
                            Chip(label: Text('${_result!.uniquePlates.length} unique plates')),
                            Chip(
                              label: Text(
                                '${_result!.tripleRidingCount} triple-riding',
                              ),
                            ),
                            Chip(
                              label: Text(
                                '${_result!.inferenceMs.toStringAsFixed(0)} ms',
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Expanded(
                          child: _result!.events.isEmpty
                              ? const Center(
                                  child: Text('No vehicles detected in sampled frames.'),
                                )
                              : ListView.separated(
                                  itemCount: _result!.events.length,
                                  separatorBuilder: (_, _) =>
                                      const Divider(height: 1),
                                  itemBuilder: (ctx, idx) {
                                    final ev = _result!.events[idx];
                                    return ListTile(
                                      leading: CircleAvatar(
                                        child: Text(
                                          '${ev.timestampSec.toStringAsFixed(0)}s',
                                          style: const TextStyle(fontSize: 12),
                                        ),
                                      ),
                                      title: Text(
                                        ev.normalizedPlate.isNotEmpty
                                            ? '${ev.normalizedPlate} • ${ev.vehicleType.toUpperCase()}'
                                            : ev.vehicleType.toUpperCase(),
                                        style: const TextStyle(
                                          fontWeight: FontWeight.w700,
                                        ),
                                      ),
                                      subtitle: Text(
                                        'Confidence ${(ev.confidence * 100).toStringAsFixed(0)}%'
                                        '${ev.rtoOffice != null ? " • ${ev.rtoOffice}" : ""}',
                                      ),
                                      trailing: ev.tripleRidingDetected
                                          ? const Chip(
                                              label: Text('TRIPLE RIDING'),
                                            )
                                          : null,
                                    );
                                  },
                                ),
                        ),
                      ],
                    ),
                  ),
          ),
        ),
      ],
    );
  }
}
