import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/auth/presentation/login_screen.dart';
import '../features/auth/presentation/splash_screen.dart';
import '../features/cameras/presentation/cameras_screens.dart';
import '../features/dashboard/presentation/mobile_dashboard_screen.dart';
import '../features/evidence/presentation/evidence_viewer_screen.dart';
import '../features/notifications/presentation/notifications_screen.dart';
import '../features/profile/presentation/profile_and_settings_screens.dart';
import '../features/scanner/presentation/mobile_scanner_screen.dart';
import '../features/vehicles/presentation/vehicle_search_screen.dart';
import '../features/violations/presentation/violations_screens.dart';
import '../providers/auth_provider.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final authNotifier = _RouterAuthRefresh(ref);

  return GoRouter(
    initialLocation: '/splash',
    refreshListenable: authNotifier,
    redirect: (context, state) {
      final authState = ref.read(authProvider);
      final location = state.matchedLocation;

      if (authState.isLoading && authState.valueOrNull == null) {
        return location == '/splash' ? null : '/splash';
      }

      final isLoggedIn = authState.valueOrNull != null;
      if (!isLoggedIn) {
        return location == '/login' ? null : '/login';
      }

      if (location == '/splash' || location == '/login') {
        return '/dashboard';
      }
      return null;
    },
    routes: [
      GoRoute(path: '/splash', builder: (_, _) => const SplashScreen()),
      GoRoute(path: '/login', builder: (_, _) => const LoginScreen()),
      GoRoute(
        path: '/cameras/:id',
        builder: (_, state) => CameraDetailScreen(
          cameraId: state.pathParameters['id']!,
        ),
      ),
      GoRoute(
        path: '/violations/:id',
        builder: (_, state) => ViolationDetailScreen(
          violationId: state.pathParameters['id']!,
        ),
      ),
      GoRoute(
        path: '/evidence/:id',
        builder: (_, state) => EvidenceViewerScreen(
          evidenceId: state.pathParameters['id']!,
        ),
      ),
      GoRoute(path: '/vehicles', builder: (_, _) => const VehicleSearchScreen()),
      GoRoute(path: '/scanner', builder: (_, _) => const MobileScannerScreen()),
      GoRoute(path: '/notifications', builder: (_, _) => const NotificationsScreen()),
      GoRoute(path: '/settings', builder: (_, _) => const MobileSettingsScreen()),
      ShellRoute(
        builder: (context, state, child) => _MobileShell(
          currentPath: state.matchedLocation,
          child: child,
        ),
        routes: [
          GoRoute(path: '/dashboard', builder: (_, _) => const MobileDashboardScreen()),
          GoRoute(path: '/cameras', builder: (_, _) => const CameraListScreen()),
          GoRoute(path: '/violations', builder: (_, _) => const ViolationListScreen()),
          GoRoute(path: '/profile', builder: (_, _) => const OfficerProfileScreen()),
        ],
      ),
    ],
  );
});

class _RouterAuthRefresh extends ChangeNotifier {
  _RouterAuthRefresh(Ref ref) {
    ref.listen(authProvider, (_, _) => notifyListeners());
  }
}

class _MobileShell extends ConsumerWidget {
  const _MobileShell({required this.currentPath, required this.child});

  final String currentPath;
  final Widget child;

  static const _tabs = ['/dashboard', '/cameras', '/violations', '/profile'];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final selectedIndex = _tabs.indexOf(currentPath).clamp(0, _tabs.length - 1);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Drishti • Jaipur'),
        actions: [
          IconButton(
            tooltip: 'Scan Vehicle Camera',
            icon: const Icon(Icons.camera_alt_outlined),
            onPressed: () => context.push('/scanner'),
          ),
          IconButton(
            tooltip: 'Vehicle Search',
            icon: const Icon(Icons.search),
            onPressed: () => context.push('/vehicles'),
          ),
          IconButton(
            tooltip: 'Notifications',
            icon: const Icon(Icons.notifications_outlined),
            onPressed: () => context.push('/notifications'),
          ),
        ],
      ),
      body: child,
      bottomNavigationBar: NavigationBar(
        selectedIndex: selectedIndex,
        onDestinationSelected: (idx) => context.go(_tabs[idx]),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.videocam_outlined), label: 'Cameras'),
          NavigationDestination(icon: Icon(Icons.warning_amber_outlined), label: 'Violations'),
          NavigationDestination(icon: Icon(Icons.person_outline), label: 'Profile'),
        ],
      ),
    );
  }
}
