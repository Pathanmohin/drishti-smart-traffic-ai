import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';

/// Tracked vehicles, live capture thumbnails & ANPR registration history view.
class VehiclesScreen extends ConsumerStatefulWidget {
  const VehiclesScreen({super.key});

  @override
  ConsumerState<VehiclesScreen> createState() => _VehiclesScreenState();
}

class _VehiclesScreenState extends ConsumerState<VehiclesScreen> {
  final Map<String, Future<Uint8List?>> _thumbFutures = {};

  Future<Uint8List?> _getThumbFuture(VehicleModel veh) {
    final key = '${veh.id}_${veh.latestPlateId ?? "none"}';
    return _thumbFutures.putIfAbsent(
      key,
      () => ref.read(adminRepositoryProvider).fetchVehiclePhoto(veh.id),
    );
  }

  void _refresh() {
    setState(() => _thumbFutures.clear());
    ref.invalidate(adminVehiclesProvider);
  }

  void _openVehicleGallery(VehicleModel veh) {
    showDialog<void>(
      context: context,
      builder: (ctx) => _VehicleDetailDialog(
        vehicle: veh,
        onChanged: _refresh,
      ),
    );
  }

  Future<void> _editVehicleRow(VehicleModel veh) async {
    final updated = await _showEditVehicleDialog(context, ref, veh);
    if (updated != null) {
      _refresh();
      ref.invalidate(adminSummaryProvider);
    }
  }

  @override
  Widget build(BuildContext context) {
    final vehiclesAsync = ref.watch(adminVehiclesProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            SizedBox(
              width: 340,
              child: TextField(
                decoration: const InputDecoration(
                  hintText: 'Filter by registration plate...',
                  prefixIcon: Icon(Icons.search),
                ),
                onChanged: (v) =>
                    ref.read(adminVehicleFilterProvider.notifier).state = v,
              ),
            ),
            const Spacer(),
            OutlinedButton.icon(
              onPressed: _refresh,
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Refresh'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: vehiclesAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (vehicles) {
                if (vehicles.isEmpty) {
                  return const Center(child: Text('No vehicle records found.'));
                }
                return SingleChildScrollView(
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: DataTable(
                      columnSpacing: 18,
                      horizontalMargin: 16,
                      dataRowMinHeight: 58,
                      dataRowMaxHeight: 68,
                      columns: const [
                        DataColumn(label: Text('Photo')),
                        DataColumn(label: Text('Registration Number')),
                        DataColumn(label: Text('Type')),
                        DataColumn(label: Text('Count')),
                        DataColumn(label: Text('Last Seen')),
                        DataColumn(label: Text('Actions')),
                      ],
                      rows: vehicles.map((veh) {
                        return DataRow(
                          cells: [
                            DataCell(
                              InkWell(
                                onTap: () => _openVehicleGallery(veh),
                                borderRadius: BorderRadius.circular(8),
                                child: veh.hasPhoto
                                    ? FutureBuilder<Uint8List?>(
                                        future: _getThumbFuture(veh),
                                        builder: (context, snap) {
                                          final bytes = snap.data;
                                          if (snap.connectionState ==
                                              ConnectionState.waiting) {
                                            return Container(
                                              width: 68,
                                              height: 44,
                                              decoration: BoxDecoration(
                                                color: const Color(0xFFF1F5F9),
                                                borderRadius:
                                                    BorderRadius.circular(8),
                                              ),
                                              child: const Center(
                                                child: SizedBox(
                                                  width: 16,
                                                  height: 16,
                                                  child:
                                                      CircularProgressIndicator(
                                                    strokeWidth: 2,
                                                  ),
                                                ),
                                              ),
                                            );
                                          }
                                          if (bytes == null) {
                                            return _NoPhotoBadge();
                                          }
                                          return ClipRRect(
                                            borderRadius:
                                                BorderRadius.circular(8),
                                            child: Image.memory(
                                              bytes,
                                              width: 68,
                                              height: 44,
                                              fit: BoxFit.cover,
                                            ),
                                          );
                                        },
                                      )
                                    : _NoPhotoBadge(),
                              ),
                            ),
                            DataCell(
                              InkWell(
                                onTap: () => _openVehicleGallery(veh),
                                child: Text(
                                  veh.registrationNumber ?? 'UNKNOWN',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    letterSpacing: 0.4,
                                  ),
                                ),
                              ),
                            ),
                            DataCell(Text(veh.vehicleType.toUpperCase())),
                            DataCell(Text('${veh.totalDetections}')),
                            DataCell(
                              Text(
                                veh.lastDetectedAt
                                    .toLocal()
                                    .toString()
                                    .split('.')
                                    .first,
                              ),
                            ),
                            DataCell(
                              Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  IconButton(
                                    tooltip: 'Inspect Photo & History',
                                    icon: const Icon(
                                      Icons.photo_library_outlined,
                                      size: 19,
                                      color: AdminTheme.primaryIndigo,
                                    ),
                                    onPressed: () => _openVehicleGallery(veh),
                                  ),
                                  IconButton(
                                    tooltip: 'Edit / Correct Plate',
                                    icon: const Icon(
                                      Icons.edit_outlined,
                                      size: 19,
                                    ),
                                    onPressed: () => _editVehicleRow(veh),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        );
                      }).toList(),
                    ),
                  ),
                );
              },
            ),
          ),
        ),
      ],
    );
  }
}

class _NoPhotoBadge extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Container(
      width: 72,
      height: 48,
      decoration: BoxDecoration(
        color: const Color(0xFFF1F5F9),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: const Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.no_photography_outlined, size: 16, color: Color(0xFF94A3B8)),
          Text(
            'No photo',
            style: TextStyle(fontSize: 9, color: Color(0xFF64748B)),
          ),
        ],
      ),
    );
  }
}

Future<VehicleDetailModel?> _showEditVehicleDialog(
  BuildContext context,
  WidgetRef ref,
  VehicleModel vehicle,
) async {
  final plateCtrl = TextEditingController(text: vehicle.registrationNumber ?? '');
  const types = [
    'car',
    'motorcycle',
    'scooter',
    'auto_rickshaw',
    'bus',
    'truck',
    'other',
  ];
  var selectedType =
      types.contains(vehicle.vehicleType) ? vehicle.vehicleType : 'other';

  final confirmed = await showDialog<bool>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setLocal) => AlertDialog(
        title: const Text('Edit / Correct Vehicle Plate'),
        content: SizedBox(
          width: 400,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'Fix OCR typos (e.g. RJ59S1057 -> RJ59SK1057 or 01C06187 -> RJ01CD8187). '
                'If the corrected plate already exists, detections and photos merge automatically.',
                style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: plateCtrl,
                textCapitalization: TextCapitalization.characters,
                decoration: const InputDecoration(
                  labelText: 'Registration Number',
                  hintText: 'RJ14AB1234',
                ),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: selectedType,
                decoration: const InputDecoration(labelText: 'Vehicle Type'),
                items: types
                    .map(
                      (t) => DropdownMenuItem(
                        value: t,
                        child: Text(t.toUpperCase()),
                      ),
                    )
                    .toList(),
                onChanged: (v) => setLocal(() => selectedType = v ?? selectedType),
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
            child: const Text('Save Changes'),
          ),
        ],
      ),
    ),
  );

  if (confirmed != true) return null;
  final plateText = plateCtrl.text.trim();
  if (plateText.length < 4) return null;

  return ref.read(adminRepositoryProvider).updateVehicle(
        vehicle.id,
        registrationNumber: plateText,
        vehicleType: selectedType,
      );
}

class _VehicleDetailDialog extends ConsumerStatefulWidget {
  const _VehicleDetailDialog({
    required this.vehicle,
    required this.onChanged,
  });

  final VehicleModel vehicle;
  final VoidCallback onChanged;

  @override
  ConsumerState<_VehicleDetailDialog> createState() =>
      _VehicleDetailDialogState();
}

class _VehicleDetailDialogState extends ConsumerState<_VehicleDetailDialog> {
  late VehicleModel _currentVehicle;
  VehicleDetailModel? _detail;
  String? _selectedPlateId;
  String _kind = 'vehicle';
  Uint8List? _photoBytes;
  bool _loadingDetail = true;
  bool _loadingPhoto = false;

  @override
  void initState() {
    super.initState();
    _currentVehicle = widget.vehicle;
    _loadDetail();
  }

  Future<void> _loadDetail({String? overrideId}) async {
    try {
      final detail = await ref
          .read(adminRepositoryProvider)
          .getVehicleDetail(overrideId ?? _currentVehicle.id);
      if (!mounted) return;
      final firstWithPhoto = detail.plates.cast<VehiclePlateModel?>().firstWhere(
            (p) => p != null && p.hasPhoto,
            orElse: () => null,
          );
      setState(() {
        _currentVehicle = detail;
        _detail = detail;
        _selectedPlateId = firstWithPhoto?.id;
        _loadingDetail = false;
      });
      if (firstWithPhoto != null) {
        await _loadPhoto(firstWithPhoto.id, _kind);
      }
    } catch (_) {
      if (mounted) setState(() => _loadingDetail = false);
    }
  }

  Future<void> _editCurrent() async {
    final updated = await _showEditVehicleDialog(context, ref, _currentVehicle);
    if (updated == null || !mounted) return;
    widget.onChanged();
    ref.invalidate(adminSummaryProvider);
    setState(() {
      _currentVehicle = updated;
      _loadingDetail = true;
    });
    await _loadDetail(overrideId: updated.id);
  }

  Future<void> _deleteCurrent() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete Vehicle Record?'),
        content: Text(
          'Remove ${_currentVehicle.registrationNumber ?? "this vehicle"} from tracked registry?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: AdminTheme.dangerRed),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    await ref.read(adminRepositoryProvider).deleteVehicle(_currentVehicle.id);
    widget.onChanged();
    ref.invalidate(adminSummaryProvider);
    if (mounted) Navigator.of(context).pop();
  }

  Future<void> _loadPhoto(String plateId, String kind) async {
    setState(() {
      _selectedPlateId = plateId;
      _kind = kind;
      _loadingPhoto = true;
    });
    final bytes = await ref
        .read(adminRepositoryProvider)
        .fetchVehiclePlatePhoto(plateId, kind: kind);
    if (!mounted) return;
    setState(() {
      _photoBytes = bytes;
      _loadingPhoto = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final plates = _detail?.plates ?? const <VehiclePlateModel>[];
    return Dialog(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 880, maxHeight: 620),
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  const Icon(Icons.directions_car_rounded,
                      color: AdminTheme.primaryIndigo),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      '${_currentVehicle.registrationNumber ?? "UNKNOWN"} • ${_currentVehicle.vehicleType.toUpperCase()} (${_currentVehicle.totalDetections} detections)',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: _editCurrent,
                    icon: const Icon(Icons.edit_outlined, size: 17),
                    label: const Text('Edit Plate'),
                  ),
                  const SizedBox(width: 8),
                  IconButton(
                    tooltip: 'Delete Record',
                    onPressed: _deleteCurrent,
                    icon: const Icon(
                      Icons.delete_outline,
                      color: AdminTheme.dangerRed,
                    ),
                  ),
                  IconButton(
                    onPressed: () => Navigator.of(context).pop(),
                    icon: const Icon(Icons.close),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Expanded(
                child: _loadingDetail
                    ? const Center(child: CircularProgressIndicator())
                    : Row(
                        children: [
                          Expanded(
                            flex: 2,
                            child: Container(
                              decoration: BoxDecoration(
                                border: Border.all(color: const Color(0xFFE2E8F0)),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: plates.isEmpty
                                  ? const Center(
                                      child: Text('No ANPR detections recorded.'),
                                    )
                                  : ListView.separated(
                                      itemCount: plates.length,
                                      separatorBuilder: (_, _) =>
                                          const Divider(height: 1),
                                      itemBuilder: (ctx, idx) {
                                        final p = plates[idx];
                                        return ListTile(
                                          dense: true,
                                          selected: p.id == _selectedPlateId,
                                          leading: Icon(
                                            p.hasPhoto
                                                ? Icons.photo_camera_rounded
                                                : Icons.image_not_supported_outlined,
                                            size: 20,
                                            color: p.hasPhoto
                                                ? AdminTheme.primaryIndigo
                                                : const Color(0xFF94A3B8),
                                          ),
                                          title: Text(
                                            p.normalizedPlate.isNotEmpty
                                                ? p.normalizedPlate
                                                : p.rawOcrText,
                                            style: const TextStyle(
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                          subtitle: Text(
                                            '${p.detectedAt.toLocal().toString().split(".").first} • OCR ${(p.ocrConfidence * 100).toStringAsFixed(0)}%',
                                          ),
                                          onTap: p.hasPhoto
                                              ? () => _loadPhoto(p.id, _kind)
                                              : null,
                                        );
                                      },
                                    ),
                            ),
                          ),
                          const SizedBox(width: 16),
                          Expanded(
                            flex: 3,
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                if (_selectedPlateId != null)
                                  Row(
                                    children: [
                                      ChoiceChip(
                                        label: const Text('Vehicle Photo'),
                                        selected: _kind == 'vehicle',
                                        onSelected: (_) => _loadPhoto(
                                            _selectedPlateId!, 'vehicle'),
                                      ),
                                      const SizedBox(width: 8),
                                      ChoiceChip(
                                        label: const Text('Number Plate Crop'),
                                        selected: _kind == 'plate',
                                        onSelected: (_) => _loadPhoto(
                                            _selectedPlateId!, 'plate'),
                                      ),
                                    ],
                                  ),
                                const SizedBox(height: 10),
                                Expanded(
                                  child: Container(
                                    decoration: BoxDecoration(
                                      color: const Color(0xFF0F172A),
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    clipBehavior: Clip.antiAlias,
                                    child: _loadingPhoto
                                        ? const Center(
                                            child: CircularProgressIndicator(),
                                          )
                                        : _photoBytes == null
                                            ? const Center(
                                                child: Text(
                                                  'No captured photo for this detection.\nNew live scans automatically attach photos.',
                                                  textAlign: TextAlign.center,
                                                  style: TextStyle(
                                                    color: Colors.white70,
                                                  ),
                                                ),
                                              )
                                            : InteractiveViewer(
                                                child: Image.memory(
                                                  _photoBytes!,
                                                  fit: BoxFit.contain,
                                                ),
                                              ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
