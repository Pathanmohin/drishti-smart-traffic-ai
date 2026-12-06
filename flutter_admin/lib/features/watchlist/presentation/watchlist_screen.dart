import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';

/// Real-time stolen, wanted, and blacklisted registration plate manager.
class WatchlistScreen extends ConsumerStatefulWidget {
  const WatchlistScreen({super.key});

  @override
  ConsumerState<WatchlistScreen> createState() => _WatchlistScreenState();
}

class _WatchlistScreenState extends ConsumerState<WatchlistScreen> {
  List<WatchlistEntryModel>? _entries;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await ref.read(adminRepositoryProvider).listWatchlist();
      if (mounted) {
        setState(() {
          _entries = list;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e.toString();
          _loading = false;
        });
      }
    }
  }

  Future<void> _addEntryDialog() async {
    final plateCtrl = TextEditingController();
    final reasonCtrl = TextEditingController();
    var category = 'stolen';
    var severity = 'critical';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Add Watchlist Vehicle'),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: plateCtrl,
                  textCapitalization: TextCapitalization.characters,
                  decoration: const InputDecoration(
                    labelText: 'Registration Number',
                    hintText: 'e.g. RJ14AB1234',
                  ),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: category,
                  decoration: const InputDecoration(labelText: 'Category'),
                  items: const [
                    DropdownMenuItem(value: 'stolen', child: Text('Stolen Vehicle')),
                    DropdownMenuItem(value: 'wanted', child: Text('Wanted / BOLO')),
                    DropdownMenuItem(value: 'blacklist', child: Text('Blacklisted')),
                    DropdownMenuItem(value: 'repeat_offender', child: Text('Repeat Offender')),
                    DropdownMenuItem(value: 'suspicious', child: Text('Suspicious / Tampered')),
                  ],
                  onChanged: (v) => setLocal(() => category = v ?? 'stolen'),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: severity,
                  decoration: const InputDecoration(labelText: 'Alert Severity'),
                  items: const [
                    DropdownMenuItem(value: 'critical', child: Text('Critical')),
                    DropdownMenuItem(value: 'high', child: Text('High')),
                    DropdownMenuItem(value: 'warning', child: Text('Warning')),
                  ],
                  onChanged: (v) => setLocal(() => severity = v ?? 'critical'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: reasonCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(
                    labelText: 'Alert Reason / FIR Ref',
                    hintText: 'e.g. FIR #402/2026 Vaishali Nagar',
                  ),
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
              child: const Text('Add to Hotlist'),
            ),
          ],
        ),
      ),
    );
    if (ok != true) return;
    final plate = plateCtrl.text.trim();
    final reason = reasonCtrl.text.trim();
    if (plate.length < 4 || reason.length < 3) return;

    await ref.read(adminRepositoryProvider).addWatchlistEntry(
          registrationNumber: plate,
          category: category,
          reason: reason,
          severity: severity,
        );
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Text(
              'Stolen, Wanted & Hotlisted Vehicles',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.w700),
            ),
            const Spacer(),
            OutlinedButton.icon(
              onPressed: _load,
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Refresh'),
            ),
            const SizedBox(width: 10),
            FilledButton.icon(
              onPressed: _addEntryDialog,
              icon: const Icon(Icons.add_alert_rounded, size: 18),
              label: const Text('Add Hotlist Plate'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(child: Text('Error: $_error'))
                    : (_entries == null || _entries!.isEmpty)
                        ? const Center(
                            child: Text(
                              'Watchlist is empty. Add stolen or wanted plates to receive instant mobile & control room alerts.',
                            ),
                          )
                        : SingleChildScrollView(
                            scrollDirection: Axis.horizontal,
                            child: DataTable(
                              columns: const [
                                DataColumn(label: Text('Plate Number')),
                                DataColumn(label: Text('Category')),
                                DataColumn(label: Text('Severity')),
                                DataColumn(label: Text('Reason')),
                                DataColumn(label: Text('Hits')),
                                DataColumn(label: Text('Action')),
                              ],
                              rows: _entries!.map((e) {
                                return DataRow(
                                  cells: [
                                    DataCell(
                                      Text(
                                        e.registrationNumber,
                                        style: const TextStyle(
                                          fontWeight: FontWeight.w700,
                                        ),
                                      ),
                                    ),
                                    DataCell(Chip(label: Text(e.category.toUpperCase()))),
                                    DataCell(
                                      Text(
                                        e.severity.toUpperCase(),
                                        style: TextStyle(
                                          fontWeight: FontWeight.w700,
                                          color: e.severity == 'critical'
                                              ? AdminTheme.dangerRed
                                              : AdminTheme.warningAmber,
                                        ),
                                      ),
                                    ),
                                    DataCell(Text(e.reason)),
                                    DataCell(Text('${e.hitCount}')),
                                    DataCell(
                                      IconButton(
                                        tooltip: 'Remove from watchlist',
                                        icon: const Icon(
                                          Icons.delete_outline,
                                          color: AdminTheme.dangerRed,
                                        ),
                                        onPressed: () async {
                                          await ref
                                              .read(adminRepositoryProvider)
                                              .removeWatchlistEntry(e.id);
                                          await _load();
                                        },
                                      ),
                                    ),
                                  ],
                                );
                              }).toList(),
                            ),
                          ),
          ),
        ),
      ],
    );
  }
}
