import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/audit/presentation/audit_logs_screen.dart';
import '../features/auth/presentation/admin_login_screen.dart';
import '../features/cameras/presentation/cameras_management_screen.dart';
import '../features/dashboard/presentation/admin_dashboard_screen.dart';
import '../features/evidence/presentation/evidence_vault_screen.dart';
import '../features/monitoring/presentation/live_monitoring_screen.dart';
import '../features/monitoring/presentation/video_analyzer_screen.dart';
import '../features/officers/presentation/officers_screen.dart';
import '../features/public/presentation/citizen_portal_screen.dart';
import '../features/reports/presentation/reports_screen.dart';
import '../features/settings/presentation/settings_screen.dart';
import '../features/vehicles/presentation/vehicles_screen.dart';
import '../features/violations/presentation/violations_management_screen.dart';
import '../features/watchlist/presentation/watchlist_screen.dart';
import '../providers/auth_provider.dart';
import '../shared/widgets/admin_shell.dart';

final adminRouterProvider = Provider<GoRouter>((ref) {
  final refreshListenable = _AdminRouterRefresh(ref);

  return GoRouter(
    initialLocation: '/dashboard',
    refreshListenable: refreshListenable,
    redirect: (context, state) {
      final authState = ref.read(authProvider);
      final location = state.matchedLocation;

      if (location == '/citizen-portal') {
        return null;
      }

      if (authState.isLoading && authState.valueOrNull == null) {
        return null;
      }

      final isLoggedIn = authState.valueOrNull != null;
      if (!isLoggedIn) {
        return location == '/login' ? null : '/login';
      }
      if (location == '/login') {
        return '/dashboard';
      }
      return null;
    },
    routes: [
      GoRoute(
        path: '/login',
        builder: (_, _) => const AdminLoginScreen(),
      ),
      GoRoute(
        path: '/citizen-portal',
        builder: (_, _) => const CitizenPortalScreen(),
      ),
      ShellRoute(
        builder: (context, state, child) => AdminShell(
          currentPath: state.matchedLocation,
          child: child,
        ),
        routes: [
          GoRoute(path: '/dashboard', builder: (_, _) => const AdminDashboardScreen()),
          GoRoute(path: '/monitoring', builder: (_, _) => const LiveMonitoringScreen()),
          GoRoute(path: '/video-analyzer', builder: (_, _) => const VideoAnalyzerScreen()),
          GoRoute(path: '/cameras', builder: (_, _) => const CamerasManagementScreen()),
          GoRoute(path: '/violations', builder: (_, _) => const ViolationsManagementScreen()),
          GoRoute(path: '/watchlist', builder: (_, _) => const WatchlistScreen()),
          GoRoute(path: '/vehicles', builder: (_, _) => const VehiclesScreen()),
          GoRoute(path: '/evidence', builder: (_, _) => const EvidenceVaultScreen()),
          GoRoute(path: '/officers', builder: (_, _) => const OfficersScreen()),
          GoRoute(path: '/reports', builder: (_, _) => const ReportsScreen()),
          GoRoute(path: '/audit', builder: (_, _) => const AuditLogsScreen()),
          GoRoute(path: '/settings', builder: (_, _) => const SettingsScreen()),
        ],
      ),
    ],
  );
});

class _AdminRouterRefresh extends ChangeNotifier {
  _AdminRouterRefresh(Ref ref) {
    ref.listen(authProvider, (_, _) => notifyListeners());
  }
}
