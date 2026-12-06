import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../providers/admin_providers.dart';

/// Traffic department officer and RBAC role management view.
class OfficersScreen extends ConsumerWidget {
  const OfficersScreen({super.key});

  Future<void> _showCreateOfficerDialog(
    BuildContext context,
    WidgetRef ref,
  ) async {
    final emailCtrl = TextEditingController();
    final nameCtrl = TextEditingController();
    final passCtrl = TextEditingController();
    final badgeCtrl = TextEditingController();
    String selectedRole = 'field_officer';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          title: const Text('Add Officer / Operator'),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Full Name'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: emailCtrl,
                  decoration: const InputDecoration(labelText: 'Official Email'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: badgeCtrl,
                  decoration: const InputDecoration(labelText: 'Badge Number'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: passCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Initial Password (8+ chars, Upper/Lower/Digit)',
                  ),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: selectedRole,
                  decoration: const InputDecoration(labelText: 'Role'),
                  items: const [
                    DropdownMenuItem(value: 'field_officer', child: Text('Field Officer')),
                    DropdownMenuItem(value: 'supervisor', child: Text('Supervisor')),
                    DropdownMenuItem(
                      value: 'control_room_operator',
                      child: Text('Control Room Operator'),
                    ),
                    DropdownMenuItem(value: 'traffic_admin', child: Text('Traffic Admin')),
                    DropdownMenuItem(value: 'auditor', child: Text('Auditor')),
                  ],
                  onChanged: (v) => setLocal(() => selectedRole = v ?? 'field_officer'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Create')),
          ],
        ),
      ),
    );
    if (ok != true) return;

    await ref.read(adminRepositoryProvider).createOfficer({
      'full_name': nameCtrl.text.trim(),
      'email': emailCtrl.text.trim(),
      'badge_number': badgeCtrl.text.trim().isEmpty ? null : badgeCtrl.text.trim(),
      'password': passCtrl.text,
      'role_names': [selectedRole],
    });
    ref.invalidate(adminOfficersProvider);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final officersAsync = ref.watch(adminOfficersProvider);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            const Spacer(),
            FilledButton.icon(
              onPressed: () => _showCreateOfficerDialog(context, ref),
              icon: const Icon(Icons.person_add_outlined),
              label: const Text('Add Officer'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Expanded(
          child: Card(
            child: officersAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Center(child: Text('Error: $err')),
              data: (officers) => SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: DataTable(
                  columns: const [
                    DataColumn(label: Text('Name')),
                    DataColumn(label: Text('Email')),
                    DataColumn(label: Text('Badge')),
                    DataColumn(label: Text('Roles')),
                    DataColumn(label: Text('Active')),
                    DataColumn(label: Text('Action')),
                  ],
                  rows: officers
                      .map(
                        (u) => DataRow(
                          cells: [
                            DataCell(Text(u.fullName)),
                            DataCell(Text(u.email)),
                            DataCell(Text(u.badgeNumber ?? '-')),
                            DataCell(Text(u.roles.join(', '))),
                            DataCell(Text(u.isActive ? 'Yes' : 'No')),
                            DataCell(
                              TextButton(
                                onPressed: () async {
                                  await ref
                                      .read(adminRepositoryProvider)
                                      .toggleOfficerActive(u.id, !u.isActive);
                                  ref.invalidate(adminOfficersProvider);
                                },
                                child: Text(u.isActive ? 'Deactivate' : 'Activate'),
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
