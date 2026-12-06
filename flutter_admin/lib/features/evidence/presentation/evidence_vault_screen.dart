import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../providers/admin_providers.dart';

/// Evidence inspection & SHA-256 tamper verification console.
class EvidenceVaultScreen extends ConsumerStatefulWidget {
  const EvidenceVaultScreen({super.key});

  @override
  ConsumerState<EvidenceVaultScreen> createState() =>
      _EvidenceVaultScreenState();
}

class _EvidenceVaultScreenState extends ConsumerState<EvidenceVaultScreen> {
  String? _selectedEvidenceId;
  String _artifact = 'annotated';
  Uint8List? _bytes;
  String? _verifyResult;
  bool _loading = false;

  Future<void> _loadMedia(String evidenceId, String artifact) async {
    setState(() {
      _selectedEvidenceId = evidenceId;
      _artifact = artifact;
      _loading = true;
      _verifyResult = null;
    });
    try {
      final bytes = await ref
          .read(adminRepositoryProvider)
          .fetchEvidenceMedia(evidenceId, artifact);
      final verify =
          await ref.read(adminRepositoryProvider).verifyEvidence(evidenceId);
      if (mounted) {
        setState(() {
          _bytes = bytes;
          _verifyResult =
              '${verify['verified'] == true ? "SHA-256 VERIFIED" : "FAILED"}: ${verify['message']}';
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _bytes = null;
          _verifyResult = 'Media unavailable: $e';
          _loading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final violationsAsync = ref.watch(adminViolationsProvider);

    return Row(
      children: [
        Expanded(
          flex: 2,
          child: Card(
            child: violationsAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (items) {
                final withEv = items.where((v) => v.evidenceId != null).toList();
                if (withEv.isEmpty) {
                  return const Center(child: Text('No evidence bundles recorded yet.'));
                }
                return ListView.separated(
                  itemCount: withEv.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (ctx, idx) {
                    final v = withEv[idx];
                    return ListTile(
                      selected: v.evidenceId == _selectedEvidenceId,
                      title: Text(v.referenceCode),
                      subtitle: Text('${v.violationType} • ${v.registrationNumber ?? "PENDING"}'),
                      onTap: () => _loadMedia(v.evidenceId!, _artifact),
                    );
                  },
                );
              },
            ),
          ),
        ),
        const SizedBox(width: 16),
        Expanded(
          flex: 3,
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: _selectedEvidenceId == null
                  ? const Center(child: Text('Select a violation on the left to inspect evidence.'))
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            for (final key in ['annotated', 'original', 'vehicle', 'plate'])
                              Padding(
                                padding: const EdgeInsets.only(right: 8),
                                child: ChoiceChip(
                                  label: Text(key.toUpperCase()),
                                  selected: _artifact == key,
                                  onSelected: (_) =>
                                      _loadMedia(_selectedEvidenceId!, key),
                                ),
                              ),
                          ],
                        ),
                        if (_verifyResult != null) ...[
                          const SizedBox(height: 12),
                          Text(
                            _verifyResult!,
                            style: TextStyle(
                              fontWeight: FontWeight.w600,
                              color: _verifyResult!.startsWith('SHA-256 VERIFIED')
                                  ? AdminTheme.successGreen
                                  : AdminTheme.dangerRed,
                            ),
                          ),
                        ],
                        const SizedBox(height: 12),
                        Expanded(
                          child: _loading
                              ? const Center(child: CircularProgressIndicator())
                              : _bytes == null
                                  ? const Center(child: Text('Artifact not available.'))
                                  : InteractiveViewer(
                                      child: Image.memory(_bytes!, fit: BoxFit.contain),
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
