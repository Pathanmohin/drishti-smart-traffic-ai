import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';

/// System thresholds, evidence retention, and SSD storage maintenance screen.
class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  StorageStatsModel? _storageStats;
  bool _cleaning = false;
  String? _cleanupMessage;

  @override
  void initState() {
    super.initState();
    _loadStorageStats();
  }

  Future<void> _loadStorageStats() async {
    try {
      final stats = await ref.read(adminRepositoryProvider).getStorageStats();
      if (mounted) setState(() => _storageStats = stats);
    } catch (_) {}
  }

  Future<void> _runCleanup() async {
    setState(() {
      _cleaning = true;
      _cleanupMessage = null;
    });
    try {
      final res =
          await ref.read(adminRepositoryProvider).cleanupVehicleStorage();
      await _loadStorageStats();
      if (mounted) {
        setState(() {
          _cleaning = false;
          _cleanupMessage =
              'Deleted ${res['deleted_files']} expired photo(s), reclaimed ${res['reclaimed_mb']} MB.';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _cleaning = false;
          _cleanupMessage = 'Cleanup error: $e';
        });
      }
    }
  }

  Future<void> _editSetting(
    BuildContext context,
    SystemSettingItem item,
  ) async {
    final jsonCtrl = TextEditingController(
      text: const JsonEncoder.withIndent('  ').convert(item.value),
    );
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Edit ${item.key}'),
        content: SizedBox(
          width: 460,
          child: TextField(
            controller: jsonCtrl,
            maxLines: 8,
            decoration: const InputDecoration(labelText: 'JSON Value'),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
        ],
      ),
    );
    if (ok != true) return;

    final parsed = jsonDecode(jsonCtrl.text) as Map<String, dynamic>;
    await ref.read(adminRepositoryProvider).updateSetting(item.key, parsed);
    ref.invalidate(adminSettingsProvider);
  }

  @override
  Widget build(BuildContext context) {
    final settingsAsync = ref.watch(adminSettingsProvider);

    return settingsAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (err, _) => Center(child: Text('Error loading settings: $err')),
      data: (items) => ListView(
        children: [
          Card(
            margin: const EdgeInsets.only(bottom: 16),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  const Icon(Icons.sd_storage_outlined, size: 32),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'SSD Evidence & Vehicle Photo Storage',
                          style: TextStyle(fontWeight: FontWeight.w700),
                        ),
                        Text(
                          _storageStats == null
                              ? 'Checking disk usage...'
                              : 'Total: ${_storageStats!.totalMb} MB (${_storageStats!.evidenceFiles} evidence files, ${_storageStats!.vehicleCaptureFiles} live vehicle photos = ${_storageStats!.vehicleCapturesMb} MB)',
                        ),
                        if (_cleanupMessage != null)
                          Text(
                            _cleanupMessage!,
                            style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              color: Color(0xFF0F766E),
                            ),
                          ),
                      ],
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: _cleaning ? null : _runCleanup,
                    icon: const Icon(Icons.cleaning_services_outlined, size: 18),
                    label: Text(_cleaning ? 'Cleaning...' : 'Prune Expired Photos'),
                  ),
                ],
              ),
            ),
          ),
          ...items.map(
            (s) => Card(
              margin: const EdgeInsets.only(bottom: 12),
              child: ListTile(
                contentPadding: const EdgeInsets.all(16),
                title: Text(
                  '${s.key} (${s.category})',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                subtitle: Text(
                  '${s.description ?? ""}\n${jsonEncode(s.value)}',
                ),
                isThreeLine: true,
                trailing: OutlinedButton(
                  onPressed: () => _editSetting(context, s),
                  child: const Text('Edit'),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
