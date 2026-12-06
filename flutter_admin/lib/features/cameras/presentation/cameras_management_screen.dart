import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../providers/admin_providers.dart';

/// Camera inventory management: register RTSP/file feeds, test streams, deactivate.
class CamerasManagementScreen extends ConsumerWidget {
  const CamerasManagementScreen({super.key});

  Future<void> _showAddDialog(BuildContext context, WidgetRef ref) async {
    final codeCtrl = TextEditingController();
    final nameCtrl = TextEditingController();
    final locCtrl = TextEditingController();
    final sourceCtrl = TextEditingController();
    String sourceType = 'rtsp';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Register Traffic Camera'),
          content: SizedBox(
            width: 440,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: codeCtrl,
                  decoration: const InputDecoration(labelText: 'Camera Code (e.g. JPR-CAM-002)'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Camera Name'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: locCtrl,
                  decoration: const InputDecoration(labelText: 'Location (Jaipur Junction)'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: sourceType,
                  decoration: const InputDecoration(labelText: 'Source Type'),
                  items: const [
                    DropdownMenuItem(value: 'rtsp', child: Text('RTSP IP Stream')),
                    DropdownMenuItem(value: 'file', child: Text('Local Sample Video')),
                  ],
                  onChanged: (v) => setLocal(() => sourceType = v ?? 'rtsp'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: sourceCtrl,
                  decoration: const InputDecoration(
                    labelText: 'RTSP URL or Local Video Path',
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok != true) return;

    await ref.read(adminRepositoryProvider).createCamera({
      'code': codeCtrl.text.trim(),
      'name': nameCtrl.text.trim(),
      'location': locCtrl.text.trim(),
      'source_type': sourceType,
      'rtsp_url': sourceCtrl.text.trim(),
    });
    ref.invalidate(adminCamerasProvider);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final camerasAsync = ref.watch(adminCamerasProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            const Spacer(),
            FilledButton.icon(
              onPressed: () => _showAddDialog(context, ref),
              icon: const Icon(Icons.add_rounded),
              label: const Text('Add Camera'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: camerasAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (cameras) => SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: DataTable(
                  columns: const [
                    DataColumn(label: Text('Code')),
                    DataColumn(label: Text('Name')),
                    DataColumn(label: Text('Location')),
                    DataColumn(label: Text('Masked Source')),
                    DataColumn(label: Text('Status')),
                    DataColumn(label: Text('Actions')),
                  ],
                  rows: cameras
                      .map(
                        (cam) => DataRow(
                          cells: [
                            DataCell(Text(cam.code)),
                            DataCell(Text(cam.name)),
                            DataCell(Text(cam.location)),
                            DataCell(Text(cam.streamSourceMasked ?? '-')),
                            DataCell(Chip(label: Text(cam.status))),
                            DataCell(
                              Row(
                                children: [
                                  TextButton(
                                    onPressed: () async {
                                      final res = await ref
                                          .read(adminRepositoryProvider)
                                          .testCameraConnection(cam.id);
                                      ref.invalidate(adminCamerasProvider);
                                      if (context.mounted) {
                                        ScaffoldMessenger.of(context).showSnackBar(
                                          SnackBar(content: Text('${cam.code}: ${res['message']}')),
                                        );
                                      }
                                    },
                                    child: const Text('Test'),
                                  ),
                                  if (cam.isActive)
                                    TextButton(
                                      onPressed: () async {
                                        await ref
                                            .read(adminRepositoryProvider)
                                            .deactivateCamera(cam.id);
                                        ref.invalidate(adminCamerasProvider);
                                      },
                                      child: const Text('Deactivate'),
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      )
                      .toList(),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}
