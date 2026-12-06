import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../config/app_config.dart';

/// Persists JWT tokens and configurable backend URL in secure storage.
class TokenStorageService {
  TokenStorageService([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _accessKey = 'smart_traffic_access_token';
  static const _refreshKey = 'smart_traffic_refresh_token';
  static const _apiUrlKey = 'smart_traffic_api_base_url';
  static const _savedEmailKey = 'smart_traffic_saved_email';
  static const _savedPasswordKey = 'smart_traffic_saved_password';

  final FlutterSecureStorage _storage;

  Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    await _storage.write(key: _accessKey, value: accessToken);
    await _storage.write(key: _refreshKey, value: refreshToken);
  }

  Future<String?> getAccessToken() => _storage.read(key: _accessKey);

  Future<String?> getRefreshToken() => _storage.read(key: _refreshKey);

  Future<void> clearTokens() async {
    await _storage.delete(key: _accessKey);
    await _storage.delete(key: _refreshKey);
  }

  Future<void> saveCredentials({
    required String email,
    required String password,
  }) async {
    await _storage.write(key: _savedEmailKey, value: email.trim());
    await _storage.write(key: _savedPasswordKey, value: password);
  }

  Future<({String email, String password})?> getSavedCredentials() async {
    try {
      final email = await _storage.read(key: _savedEmailKey);
      final password = await _storage.read(key: _savedPasswordKey);
      if (email != null &&
          email.isNotEmpty &&
          password != null &&
          password.isNotEmpty) {
        return (email: email, password: password);
      }
    } catch (_) {}
    return null;
  }

  Future<void> clearSavedCredentials() async {
    try {
      await _storage.delete(key: _savedEmailKey);
      await _storage.delete(key: _savedPasswordKey);
    } catch (_) {}
  }

  Future<void> saveApiBaseUrl(String url) async {
    await _storage.write(key: _apiUrlKey, value: url.trim());
  }

  Future<String> getApiBaseUrl() async {
    final saved = await _storage.read(key: _apiUrlKey);
    if (saved != null && saved.trim().isNotEmpty) {
      return saved.trim();
    }
    return AppConfig.apiBaseUrl;
  }
}
