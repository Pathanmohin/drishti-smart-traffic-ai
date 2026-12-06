import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../providers/traffic_providers.dart';

/// Authenticated evidence photo viewer with zoom and SHA-256 tamper verification.
class EvidenceViewerScreen extends ConsumerStatefulWidget {
  const EvidenceViewerScreen({super.key, required this.evidenceId});

  final String evidenceId;

  @override
  ConsumerState<EvidenceViewerScreen> createState() =>
      _EvidenceViewerScreenState();
}

class _EvidenceViewerScreenState extends ConsumerState<EvidenceViewerScreen> {
  String _artifact = 'annotated';
  Uint8List? _imageBytes;
  bool _loading = true;
  String? _error;
  String? _verifyMessage;

  @override
  void initState() {
    super.initState();
    _loadArtifact('annotated');
  }

  Future<void> _loadArtifact(String artifact) async {
    setState(() {
      _artifact = artifact;
      _loading = true;
      _error = null;
    });
    try {
      final bytes = await ref
          .read(trafficRepositoryProvider)
          .fetchEvidenceMedia(widget.evidenceId, artifact);
      if (mounted) {
        setState(() {
          _imageBytes = bytes;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = 'Artifact "$artifact" not available ($e)';
          _imageBytes = null;
          _loading = false;
        });
      }
    }
  }

  Future<void> _verifyChecksum() async {
    try {
      final res = await ref
          .read(trafficRepositoryProvider)
          .verifyEvidence(widget.evidenceId);
      if (mounted) {
        setState(() {
          _verifyMessage =
              '${res['verified'] == true ? "VERIFIED" : "FAILED"}: ${res['message']}';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => _verifyMessage = 'Verification error: $e');
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Evidence Viewer'),
        actions: [
          IconButton(
            tooltip: 'Verify SHA-256 Integrity',
            icon: const Icon(Icons.verified_user_outlined),
            onPressed: _verifyChecksum,
          ),
        ],
      ),
      body: Column(
        children: [
          if (_verifyMessage != null)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              color: _verifyMessage!.startsWith('VERIFIED')
                  ? const Color(0xFFDCFCE7)
                  : const Color(0xFFFEE2E2),
              child: Text(
                _verifyMessage!,
                style: TextStyle(
                  fontWeight: FontWeight.w600,
                  color: _verifyMessage!.startsWith('VERIFIED')
                      ? AppTheme.successGreen
                      : AppTheme.dangerRed,
                ),
              ),
            ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.all(12),
            child: Row(
              children: [
                for (final key in ['annotated', 'original', 'vehicle', 'plate'])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(key.toUpperCase()),
                      selected: _artifact == key,
                      onSelected: (_) => _loadArtifact(key),
                    ),
                  ),
              ],
            ),
          ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Text(_error!, textAlign: TextAlign.center),
                        ),
                      )
                    : InteractiveViewer(
                        minScale: 0.5,
                        maxScale: 4.0,
                        child: Center(
                          child: Image.memory(
                            _imageBytes!,
                            fit: BoxFit.contain,
                          ),
                        ),
                      ),
          ),
        ],
      ),
    );
  }
}
