import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/app_theme.dart';
import '../../../models/admin_models.dart';
import '../../../providers/admin_providers.dart';
import '../../../shared/utils/browser_io.dart';

/// Public unauthenticated Citizen E-Challan Verification & Appeal Portal.
class CitizenPortalScreen extends ConsumerStatefulWidget {
  const CitizenPortalScreen({super.key});

  @override
  ConsumerState<CitizenPortalScreen> createState() =>
      _CitizenPortalScreenState();
}

class _CitizenPortalScreenState extends ConsumerState<CitizenPortalScreen> {
  final _plateCtrl = TextEditingController();
  bool _loading = false;
  String? _error;
  List<PublicChallanModel>? _challans;

  @override
  void dispose() {
    _plateCtrl.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final plate = _plateCtrl.text.trim();
    if (plate.length < 4) {
      setState(() => _error = 'Enter at least 4 characters of your registration number.');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list =
          await ref.read(adminRepositoryProvider).lookupPublicChallans(plate);
      if (mounted) {
        setState(() {
          _challans = list;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = 'Unable to lookup E-Challans: $e';
          _loading = false;
        });
      }
    }
  }

  Future<void> _openAppealDialog(PublicChallanModel ch) async {
    final reasonCtrl = TextEditingController();
    final contactCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Appeal E-Challan ${ch.referenceCode}'),
        content: SizedBox(
          width: 420,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: reasonCtrl,
                maxLines: 3,
                decoration: const InputDecoration(
                  labelText: 'Appeal Reason (e.g. Incorrect OCR / Evidence Dispute)',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: contactCtrl,
                decoration: const InputDecoration(
                  labelText: 'Phone or Email (Optional)',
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
            child: const Text('Submit Appeal'),
          ),
        ],
      ),
    );
    if (ok != true || reasonCtrl.text.trim().length < 5) return;

    await ref.read(adminRepositoryProvider).submitPublicAppeal(
          referenceCode: ch.referenceCode,
          registrationNumber: ch.registrationNumber,
          reason: reasonCtrl.text.trim(),
          contact: contactCtrl.text.trim(),
        );
    await _search();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: AdminTheme.sidebarNavy,
        foregroundColor: Colors.white,
        title: const Text('Drishti Citizen E-Challan Portal'),
        actions: [
          TextButton.icon(
            onPressed: () => context.go('/login'),
            icon: const Icon(Icons.admin_panel_settings_outlined, color: Colors.white),
            label: const Text('Officer Sign In', style: TextStyle(color: Colors.white)),
          ),
          const SizedBox(width: 12),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 900),
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: _plateCtrl,
                            textCapitalization: TextCapitalization.characters,
                            onSubmitted: (_) => _search(),
                            decoration: const InputDecoration(
                              labelText: 'Vehicle Registration Number',
                              hintText: 'e.g. RJ14AB1234',
                              prefixIcon: Icon(Icons.directions_car_outlined),
                            ),
                          ),
                        ),
                        const SizedBox(width: 12),
                        FilledButton.icon(
                          onPressed: _loading ? null : _search,
                          icon: const Icon(Icons.search),
                          label: const Text('Check Challans'),
                        ),
                      ],
                    ),
                  ),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: AdminTheme.dangerRed)),
                ],
                const SizedBox(height: 16),
                Expanded(
                  child: Card(
                    child: _loading
                        ? const Center(child: CircularProgressIndicator())
                        : _challans == null
                            ? const Center(
                                child: Text(
                                  'Enter your vehicle registration number to verify pending/issued E-Challans, download receipts, or file an appeal.',
                                ),
                              )
                            : _challans!.isEmpty
                                ? const Center(
                                    child: Text('No traffic violations found for this vehicle.'),
                                  )
                                : ListView.separated(
                                    itemCount: _challans!.length,
                                    separatorBuilder: (_, _) => const Divider(height: 1),
                                    itemBuilder: (ctx, idx) {
                                      final ch = _challans![idx];
                                      return ListTile(
                                        contentPadding: const EdgeInsets.all(16),
                                        title: Text(
                                          '${ch.referenceCode} • ${ch.violationType.replaceAll('_', ' ').toUpperCase()}',
                                          style: const TextStyle(fontWeight: FontWeight.w700),
                                        ),
                                        subtitle: Text(
                                          'Location: ${ch.cameraLocation ?? "-"}\n'
                                          'Date: ${ch.detectedAt.toLocal().toString().split(".").first} • '
                                          'Fine: INR ${ch.fineAmountInr} • '
                                          'Status: ${ch.reviewStatus.toUpperCase()}'
                                          '${ch.appealStatus != null ? " (Appeal: ${ch.appealStatus})" : ""}',
                                        ),
                                        isThreeLine: true,
                                        trailing: Wrap(
                                          spacing: 8,
                                          children: [
                                            OutlinedButton.icon(
                                              onPressed: () async {
                                                final pdf = await ref
                                                    .read(adminRepositoryProvider)
                                                    .downloadPublicChallanPdf(
                                                      ch.referenceCode,
                                                      ch.registrationNumber,
                                                    );
                                                await triggerBytesDownload(
                                                  pdf,
                                                  'echallan_${ch.referenceCode}.pdf',
                                                  'application/pdf',
                                                );
                                              },
                                              icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
                                              label: const Text('PDF'),
                                            ),
                                            if (ch.appealStatus == null &&
                                                ch.reviewStatus != 'rejected')
                                              FilledButton(
                                                onPressed: () => _openAppealDialog(ch),
                                                child: const Text('Appeal'),
                                              ),
                                          ],
                                        ),
                                      );
                                    },
                                  ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
