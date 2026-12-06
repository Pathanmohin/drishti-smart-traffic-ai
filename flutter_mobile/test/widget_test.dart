import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';

import 'package:smart_traffic_mobile/features/auth/presentation/login_screen.dart';
import 'package:smart_traffic_mobile/models/auth_models.dart';
import 'package:smart_traffic_mobile/models/traffic_models.dart';
import 'package:smart_traffic_mobile/providers/auth_provider.dart';

class _IdleAuthNotifier extends AuthNotifier {
  @override
  Future<UserProfile?> build() async => null;
}

void main() {
  setUpAll(() {
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  test('TokenPair and UserProfile deserialize backend login payload', () {
    final payload = {
      'access_token': 'acc-123',
      'refresh_token': 'ref-456',
      'token_type': 'bearer',
      'expires_in_seconds': 1800,
      'user': {
        'id': '00000000-0000-0000-0000-000000000001',
        'email': 'officer@smarttraffic.dev',
        'badge_number': 'JPR-101',
        'full_name': 'Officer Test',
        'is_active': true,
        'is_superuser': false,
        'roles': ['field_officer'],
        'permissions': ['violations:read', 'violations:review'],
      },
    };

    final pair = TokenPair.fromJson(payload);
    expect(pair.accessToken, 'acc-123');
    expect(pair.user.badgeNumber, 'JPR-101');
    expect(pair.user.hasPermission('violations:review'), isTrue);
    expect(pair.user.hasPermission('users:manage'), isFalse);
  });

  testWidgets('LoginScreen validates empty email and password', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authProvider.overrideWith(_IdleAuthNotifier.new),
        ],
        child: const MaterialApp(home: LoginScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Sign In'));
    await tester.pump();

    expect(find.text('Enter a valid department email address.'), findsOneWidget);
    expect(find.text('Enter your password.'), findsOneWidget);
  });

  test('DashboardSummary and ViolationSummary deserialize API payload', () {
    final summary = DashboardSummary.fromJson({
      'total_cameras': 2,
      'active_cameras': 1,
      'total_violations': 3,
      'pending_reviews': 1,
      'approved_violations': 2,
      'rejected_violations': 0,
      'recent_violations': [
        {
          'id': 'v1',
          'reference_code': 'JPR-2026-0001',
          'camera_id': 'c1',
          'violation_type': 'no_helmet',
          'detected_at': '2026-12-04T09:00:00Z',
          'confidence': 0.92,
          'review_status': 'pending',
          'challan_status': 'not_issued',
          'registration_number': 'RJ14CA1234',
        }
      ],
    });
    expect(summary.totalCameras, 2);
    expect(summary.recentViolations.single.registrationNumber, 'RJ14CA1234');
  });

  test('MobileFrameScanResponse parses normalized vehicle boxes and plate', () {
    final scan = MobileFrameScanResponse.fromJson({
      'camera_id': 'cam-1',
      'frame_width': 1280,
      'frame_height': 720,
      'inference_device': 'mps',
      'inference_ms': 42.5,
      'vehicle_count': 1,
      'summary_message': 'Detected 1 vehicle(s).',
      'detections': [
        {
          'vehicle_type': 'motorcycle',
          'confidence': 0.91,
          'bbox_normalized': {'x1': 0.2, 'y1': 0.3, 'x2': 0.5, 'y2': 0.8},
          'raw_ocr_text': 'RJ14AB1234',
          'normalized_plate': 'RJ14AB1234',
          'ocr_confidence': 0.89,
          'needs_manual_review': false,
        }
      ],
    });
    expect(scan.vehicleCount, 1);
    expect(scan.detections.single.normalizedPlate, 'RJ14AB1234');
    expect(scan.detections.single.bboxNormalized.x2, 0.5);
  });
}
