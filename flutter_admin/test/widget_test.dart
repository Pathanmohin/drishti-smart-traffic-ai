import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';

import 'package:smart_traffic_admin/features/auth/presentation/admin_login_screen.dart';
import 'package:smart_traffic_admin/models/admin_models.dart';
import 'package:smart_traffic_admin/models/auth_models.dart';
import 'package:smart_traffic_admin/providers/auth_provider.dart';
import 'package:smart_traffic_admin/shared/widgets/kpi_card.dart';

class _IdleAuthNotifier extends AuthNotifier {
  @override
  Future<UserProfile?> build() async => null;
}

void main() {
  setUpAll(() {
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  test('UserProfile parses super_admin permissions', () {
    final user = UserProfile.fromJson({
      'id': '00000000-0000-0000-0000-000000000001',
      'email': 'admin@smarttraffic.dev',
      'full_name': 'Jaipur Admin',
      'is_active': true,
      'is_superuser': false,
      'roles': ['traffic_admin'],
      'permissions': ['cameras:write', 'users:manage'],
    });

    expect(user.hasPermission('cameras:write'), isTrue);
    expect(user.hasPermission('roles:manage'), isFalse);
  });

  testWidgets('AdminLoginScreen renders and validates empty credentials', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authProvider.overrideWith(_IdleAuthNotifier.new),
        ],
        child: const MaterialApp(home: AdminLoginScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Sign In to Console'));
    await tester.pump();

    expect(find.text('Enter a valid official email address.'), findsOneWidget);
    expect(find.text('Enter your password.'), findsOneWidget);
  });

  test('DashboardTrends parses daily series and category totals', () {
    final trends = DashboardTrends.fromJson({
      'daily_series': [
        {'date': '2026-12-04', 'total': 5},
      ],
      'category_totals': {'no_helmet': 3, 'red_light': 2},
    });
    expect(trends.dailySeries.single.total, 5);
    expect(trends.categoryTotals['no_helmet'], 3);
  });

  testWidgets('AdminKpiCard renders cleanly inside 240x148 grid cell without overflow', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Center(
            child: SizedBox(
              width: 240,
              height: 148,
              child: AdminKpiCard(
                title: 'Active / Total Cameras',
                value: '0 / 1',
                subtitle: '1 inactive',
                icon: Icons.videocam_rounded,
                accentColor: Colors.indigo,
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('0 / 1'), findsOneWidget);
    expect(find.text('Active / Total Cameras'), findsOneWidget);
  });
}
