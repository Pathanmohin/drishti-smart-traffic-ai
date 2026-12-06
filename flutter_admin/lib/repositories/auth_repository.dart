import 'package:dio/dio.dart';

import '../models/auth_models.dart';
import '../services/api_client.dart';
import '../services/token_storage_service.dart';

/// Auth API exception with user-facing error message.
class AuthException implements Exception {
  const AuthException(this.message);
  final String message;

  @override
  String toString() => message;
}

/// Handles admin/operator authentication calls separated from UI.
class AuthRepository {
  AuthRepository({
    required ApiClient apiClient,
    required TokenStorageService tokenStorage,
  })  : _apiClient = apiClient,
        _tokenStorage = tokenStorage;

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
      throw AuthException(
        detail?.toString() ?? 'Unable to connect to authentication server.',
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
      // Always wipe local tokens on logout.
    } finally {
      await _tokenStorage.clearTokens();
    }
  }
}
