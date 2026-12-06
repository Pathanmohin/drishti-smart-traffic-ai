import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../models/traffic_models.dart';
import '../../../providers/traffic_providers.dart';

/// Registration number lookup screen for field officers.
class VehicleSearchScreen extends ConsumerWidget {
  const VehicleSearchScreen({super.key});

  void _showPhotoDialog(
    BuildContext context,
    WidgetRef ref,
    VehicleModel veh,
  ) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('${veh.registrationNumber ?? "Vehicle"} (${veh.vehicleType.toUpperCase()})'),
        content: SizedBox(
          width: 340,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  height: 200,
                  child: veh.hasPhoto
                      ? FutureBuilder<Uint8List?>(
                          future: ref
                              .read(trafficRepositoryProvider)
                              .fetchVehiclePhoto(veh.id),
                          builder: (context, snap) {
                            if (snap.connectionState == ConnectionState.waiting) {
                              return const Center(
                                child: CircularProgressIndicator(),
                              );
                            }
                            if (snap.data == null) {
                              return const Center(
                                child: Text('No captured photo available.'),
                              );
                            }
                            return ClipRRect(
                              borderRadius: BorderRadius.circular(8),
                              child: InteractiveViewer(
                                child: Image.memory(snap.data!, fit: BoxFit.contain),
                              ),
                            );
                          },
                        )
                      : const Center(
                          child: Text('No captured photo for this vehicle yet.'),
                        ),
                ),
                const SizedBox(height: 12),
                const Text(
                  'Violation & Challan History',
                  style: TextStyle(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 6),
                if (veh.registrationNumber != null)
                  FutureBuilder<PaginatedResult<ViolationSummary>>(
                    future: ref.read(trafficRepositoryProvider).listViolations(
                          registrationNumber: veh.registrationNumber,
                        ),
                    builder: (context, snap) {
                      if (snap.connectionState == ConnectionState.waiting) {
                        return const Padding(
                          padding: EdgeInsets.all(8),
                          child: LinearProgressIndicator(),
                        );
                      }
                      final items = snap.data?.items ?? const [];
                      if (items.isEmpty) {
                        return const Text(
                          'Clean record — 0 violations recorded.',
                          style: TextStyle(color: Color(0xFF0F766E)),
                        );
                      }
                      return Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: items
                            .take(5)
                            .map(
                              (v) => Padding(
                                padding: const EdgeInsets.only(bottom: 4),
                                child: Text(
                                  '• ${v.referenceCode}: ${v.violationType.replaceAll("_", " ").toUpperCase()} (${v.reviewStatus})',
                                  style: const TextStyle(fontSize: 12),
                                ),
                              ),
                            )
                            .toList(),
                      );
                    },
                  ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final query = ref.watch(vehicleQueryProvider);
    final resultsAsync = ref.watch(vehicleSearchProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Vehicle Search')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: TextField(
              decoration: const InputDecoration(
                labelText: 'Registration Number',
                hintText: 'Enter e.g. RJ14AB1234',
                prefixIcon: Icon(Icons.directions_car_outlined),
              ),
              textCapitalization: TextCapitalization.characters,
              onChanged: (val) =>
                  ref.read(vehicleQueryProvider.notifier).state = val,
            ),
          ),
          Expanded(
            child: query.trim().length < 2
                ? const Center(
                    child: Text('Enter at least 2 characters to search vehicles.'),
                  )
                : resultsAsync.when(
                    loading: () =>
                        const Center(child: CircularProgressIndicator()),
                    error: (err, _) => Center(child: Text('Search failed: $err')),
                    data: (vehicles) {
                      if (vehicles.isEmpty) {
                        return const Center(
                          child: Text('No matching vehicles found.'),
                        );
                      }
                      return ListView.builder(
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        itemCount: vehicles.length,
                        itemBuilder: (context, idx) {
                          final veh = vehicles[idx];
                          return Card(
                            margin: const EdgeInsets.only(bottom: 10),
                            child: ListTile(
                              leading: const Icon(Icons.directions_car_rounded),
                              title: Text(
                                veh.registrationNumber ?? 'UNKNOWN',
                                style: const TextStyle(fontWeight: FontWeight.w700),
                              ),
                              subtitle: Text(
                                'Type: ${veh.vehicleType} • Detections: ${veh.totalDetections}',
                              ),
                              onTap: () => _showPhotoDialog(context, ref, veh),
                              trailing: IconButton(
                                tooltip: veh.hasPhoto
                                    ? 'View Photo & History'
                                    : 'View Violation History',
                                icon: Icon(
                                  veh.hasPhoto
                                      ? Icons.photo_camera_rounded
                                      : Icons.history_rounded,
                                ),
                                onPressed: () =>
                                    _showPhotoDialog(context, ref, veh),
                              ),
                            ),
                          );
                        },
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
