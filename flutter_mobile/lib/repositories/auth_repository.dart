import 'package:dio/dio.dart';

import '../models/auth_models.dart';
import '../services/api_client.dart';
import '../services/token_storage_service.dart';

/// Auth API exception with human-readable message.
class AuthException implements Exception {
  const AuthException(this.message);
  final String message;

  @override
  String toString() => message;
}

/// Handles authentication API calls separated from Flutter UI widgets.
class AuthRepository {
  AuthRepository({
    required this._apiClient,
    required this._tokenStorage,
  });

  final ApiClient _apiClient;
  final TokenStorageService _tokenStorage;

  Future<UserProfile> login({
    required String email,
    required String password,
  }) async {
    try {
      final resp = await _apiClient.dio.post<Map<String, dynamic>>(
        '/auth/login',
        data: {'email': email.trim(), 'password': password},
      );
      final pair = TokenPair.fromJson(resp.data!);
      await _tokenStorage.saveTokens(
        accessToken: pair.accessToken,
        refreshToken: pair.refreshToken,
      );
      return pair.user;
    } on DioException catch (e) {
      final detail = e.response?.data is Map<String, dynamic>
          ? (e.response!.data['detail'] ?? e.response!.data['message'])
          : null;
      if (detail != null) {
        throw AuthException(detail.toString());
      }
      final targetUrl = '${e.requestOptions.baseUrl}${e.requestOptions.path}';
      throw AuthException(
        'Cannot reach $targetUrl (${e.type.name}). Check Server URL and ensure uvicorn is running with --host 0.0.0.0.',
      );
    }
  }

  Future<UserProfile?> restoreSession() async {
    final accessToken = await _tokenStorage.getAccessToken();
    if (accessToken == null || accessToken.isEmpty) {
      return null;
    }
    try {
      final resp = await _apiClient.dio.get<Map<String, dynamic>>('/auth/me');
      return UserProfile.fromJson(resp.data!);
    } on DioException {
      await _tokenStorage.clearTokens();
      return null;
    }
  }

  Future<void> logout() async {
    try {
      final refreshToken = await _tokenStorage.getRefreshToken();
      await _apiClient.dio.post<void>(
        '/auth/logout',
        data: refreshToken != null ? {'refresh_token': refreshToken} : null,
      );
    } catch (_) {
      // Clear local credentials even if server is unreachable.
    } finally {
      await _tokenStorage.clearTokens();
    }
  }
}
