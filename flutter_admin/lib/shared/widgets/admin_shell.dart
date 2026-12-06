import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme/app_theme.dart';
import '../../providers/auth_provider.dart';

class _NavItem {
  const _NavItem(this.path, this.label, this.icon);
  final String path;
  final String label;
  final IconData icon;
}

/// Persistent enterprise sidebar + top bar shell for Flutter Web Admin.
class AdminShell extends ConsumerWidget {
  const AdminShell({
    super.key,
    required this.currentPath,
    required this.child,
  });

  final String currentPath;
  final Widget child;

  static const List<_NavItem> _items = [
    _NavItem('/dashboard', 'Dashboard', Icons.dashboard_rounded),
    _NavItem('/monitoring', 'Live Monitoring', Icons.monitor_heart_outlined),
    _NavItem('/video-analyzer', 'Video Analyzer', Icons.movie_filter_outlined),
    _NavItem('/cameras', 'Cameras', Icons.videocam_outlined),
    _NavItem('/violations', 'Violations', Icons.warning_amber_rounded),
    _NavItem('/watchlist', 'Watchlist', Icons.notification_important_outlined),
    _NavItem('/vehicles', 'Vehicles', Icons.directions_car_outlined),
    _NavItem('/evidence', 'Evidence', Icons.photo_library_outlined),
    _NavItem('/officers', 'Officers', Icons.badge_outlined),
    _NavItem('/reports', 'Reports', Icons.assessment_outlined),
    _NavItem('/audit', 'Audit Logs', Icons.policy_outlined),
    _NavItem('/settings', 'Settings', Icons.settings_outlined),
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authProvider).valueOrNull;
    final isWide = MediaQuery.sizeOf(context).width >= 960;

    return Scaffold(
      drawer: isWide ? null : Drawer(child: _buildSidebar(context)),
      body: Row(
        children: [
          if (isWide) SizedBox(width: 248, child: _buildSidebar(context)),
          Expanded(
            child: Column(
              children: [
                _buildTopBar(context, ref, user?.fullName, user?.roles, isWide),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: child,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSidebar(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [AdminTheme.sidebarNavy, Color(0xFF0D213F)],
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 22, 18, 18),
            child: Row(
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(10),
                  child: Image.asset(
                    'assets/images/drishti_logo.png',
                    width: 36,
                    height: 36,
                  ),
                ),
                const SizedBox(width: 12),
                const Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'DRISHTI',
                        style: TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w800,
                          fontSize: 16,
                          letterSpacing: 1.4,
                        ),
                      ),
                      Text(
                        'Jaipur Command Center',
                        style: TextStyle(color: Colors.white60, fontSize: 11),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const Divider(color: Colors.white12, height: 1),
          Expanded(
            child: ListView.builder(
              padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 10),
              itemCount: _items.length,
              itemBuilder: (context, index) {
                final item = _items[index];
                final active = currentPath == item.path;
                return Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Container(
                    decoration: active
                        ? BoxDecoration(
                            color: AdminTheme.primaryIndigo.withValues(alpha: 0.28),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: AdminTheme.primaryIndigo.withValues(alpha: 0.55),
                            ),
                          )
                        : null,
                    child: ListTile(
                      dense: true,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(10),
                      ),
                      leading: Icon(
                        item.icon,
                        color: active ? Colors.white : Colors.white70,
                        size: 20,
                      ),
                      title: Text(
                        item.label,
                        style: TextStyle(
                          color: active ? Colors.white : Colors.white70,
                          fontWeight: active ? FontWeight.w700 : FontWeight.w400,
                          fontSize: 14,
                        ),
                      ),
                      onTap: () {
                        if (Scaffold.maybeOf(context)?.isDrawerOpen ?? false) {
                          Navigator.of(context).pop();
                        }
                        context.go(item.path);
                      },
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildTopBar(
    BuildContext context,
    WidgetRef ref,
    String? fullName,
    List<String>? roles,
    bool isWide,
  ) {
    return Container(
      height: 64,
      padding: const EdgeInsets.symmetric(horizontal: 24),
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(bottom: BorderSide(color: AdminTheme.borderColor)),
      ),
      child: Row(
        children: [
          if (!isWide)
            Builder(
              builder: (ctx) => IconButton(
                icon: const Icon(Icons.menu),
                onPressed: () => Scaffold.of(ctx).openDrawer(),
              ),
            ),
          Text(
            _items
                .firstWhere(
                  (e) => e.path == currentPath,
                  orElse: () => _items.first,
                )
                .label,
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
          ),
          const Spacer(),
          if (roles != null && roles.isNotEmpty)
            Chip(
              label: Text(roles.first),
              visualDensity: VisualDensity.compact,
            ),
          const SizedBox(width: 12),
          Text(
            fullName ?? 'Administrator',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
          ),
          const SizedBox(width: 12),
          OutlinedButton.icon(
            onPressed: () => ref.read(authProvider.notifier).logout(),
            icon: const Icon(Icons.logout_rounded, size: 18),
            label: const Text('Logout'),
          ),
        ],
      ),
    );
  }
}
