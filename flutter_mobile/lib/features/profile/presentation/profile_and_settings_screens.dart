import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../config/app_config.dart';
import '../../../providers/auth_provider.dart';

/// Officer profile, RBAC permissions overview, and app settings navigation.
class OfficerProfileScreen extends ConsumerWidget {
  const OfficerProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authProvider).valueOrNull;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  user?.fullName ?? '-',
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 6),
                Text('Email: ${user?.email ?? "-"}'),
                Text('Badge: ${user?.badgeNumber ?? "Not assigned"}'),
                Text('Designation: ${user?.designation ?? "-"}'),
                Text('Unit: ${user?.departmentUnit ?? "-"}'),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  children: (user?.roles ?? [])
                      .map((r) => Chip(label: Text(r)))
                      .toList(),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.camera_alt_outlined),
                title: const Text('Mobile Vehicle Camera Scanner'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/scanner'),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.directions_car_outlined),
                title: const Text('Vehicle Search'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/vehicles'),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.notifications_outlined),
                title: const Text('Notifications'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/notifications'),
              ),
              const Divider(height: 1),
              ListTile(
                leading: const Icon(Icons.settings_outlined),
                title: const Text('App Settings'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/settings'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        FilledButton.icon(
          onPressed: () => ref.read(authProvider.notifier).logout(),
          icon: const Icon(Icons.logout_rounded),
          label: const Text('Logout'),
        ),
      ],
    );
  }
}

/// Mobile app environment and backend server URL configuration screen.
class MobileSettingsScreen extends ConsumerStatefulWidget {
  const MobileSettingsScreen({super.key});

  @override
  ConsumerState<MobileSettingsScreen> createState() =>
      _MobileSettingsScreenState();
}

class _MobileSettingsScreenState extends ConsumerState<MobileSettingsScreen> {
  String _currentUrl = AppConfig.apiBaseUrl;

  @override
  void initState() {
    super.initState();
    _loadUrl();
  }

  Future<void> _loadUrl() async {
    final url = await ref.read(tokenStorageProvider).getApiBaseUrl();
    if (mounted) setState(() => _currentUrl = url);
  }

  Future<void> _editUrl() async {
    final ctrl = TextEditingController(text: _currentUrl);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Backend Server URL'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(
            labelText: 'API Base URL',
            hintText: 'http://192.168.x.x:8000/api/v1',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Save'),
          ),
        ],
      ),
    );
    if (ok == true) {
      await ref.read(apiClientProvider).setBaseUrl(ctrl.text);
      await _loadUrl();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Column(
              children: [
                const ListTile(
                  title: Text('Jurisdiction'),
                  subtitle: Text(AppConfig.cityLabel),
                ),
                const Divider(height: 1),
                ListTile(
                  title: const Text('Backend Server URL'),
                  subtitle: Text(_currentUrl),
                  trailing: const Icon(Icons.edit_outlined),
                  onTap: _editUrl,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
