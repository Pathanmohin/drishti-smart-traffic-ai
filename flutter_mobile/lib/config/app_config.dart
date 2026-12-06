import 'package:flutter/foundation.dart';

/// Environment and API configuration for Smart Traffic Mobile.
class AppConfig {
  AppConfig._();

  static const String appName = 'Drishti';
  static const String appTagline = 'Smart Traffic AI • Jaipur';
  static const String cityLabel = 'Jaipur Traffic Police';

  static const String _overrideApiUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );

  /// Resolves local backend URL across Android emulator, iOS simulator, and desktop.
  static String get apiBaseUrl {
    if (_overrideApiUrl.isNotEmpty) {
      return _overrideApiUrl;
    }
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000/api/v1';
    }
    return 'http://127.0.0.1:8000/api/v1';
  }
}
