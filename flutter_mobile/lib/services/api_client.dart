import 'dart:async';

import 'package:dio/dio.dart';

import '../config/app_config.dart';
import 'token_storage_service.dart';

/// Configured Dio HTTP client with dynamic base URL, Bearer auth, and token refresh.
class ApiClient {
  ApiClient({
    required this._tokenStorage,
    this._onSessionExpired,
  }) : dio = Dio(
          BaseOptions(
            baseUrl: AppConfig.apiBaseUrl,
            connectTimeout: const Duration(seconds: 10),
            receiveTimeout: const Duration(seconds: 30),
            headers: {'Content-Type': 'application/json'},
          ),
        ) {
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: _onRequest,
        onError: _onError,
      ),
    );
  }

  final TokenStorageService _tokenStorage;
  final void Function()? _onSessionExpired;
  final Dio dio;
  Completer<bool>? _refreshCompleter;

  Future<void> setBaseUrl(String newUrl) async {
    final clean = newUrl.trim();
    if (clean.isEmpty) return;
    await _tokenStorage.saveApiBaseUrl(clean);
    dio.options.baseUrl = clean;
  }

  Future<void> _onRequest(
    RequestOptions options,
    RequestInterceptorHandler handler,
  ) async {
    final activeBase = await _tokenStorage.getApiBaseUrl();
    options.baseUrl = activeBase;
    dio.options.baseUrl = activeBase;

    final token = await _tokenStorage.getAccessToken();
    if (token != null && token.isNotEmpty) {
      options.headers['Authorization'] = 'Bearer $token';
    }
    handler.next(options);
  }

  Future<void> _onError(
    DioException err,
    ErrorInterceptorHandler handler,
  ) async {
    final requestPath = err.requestOptions.path;
    final isAuthEndpoint =
        requestPath.contains('/auth/login') || requestPath.contains('/auth/refresh');
    final alreadyRetried = err.requestOptions.extra['retried'] == true;

    if (err.response?.statusCode == 401 && !isAuthEndpoint && !alreadyRetried) {
      final refreshed = await _tryRefresh();
      if (refreshed) {
        final newAccess = await _tokenStorage.getAccessToken();
        final opts = err.requestOptions;
        opts.extra['retried'] = true;
        opts.headers['Authorization'] = 'Bearer $newAccess';
        try {
          final response = await dio.fetch(opts);
          return handler.resolve(response);
        } on DioException catch (retryErr) {
          return handler.next(retryErr);
        }
      }
      await _tokenStorage.clearTokens();
      _onSessionExpired?.call();
    }

    handler.next(err);
  }

  Future<bool> _tryRefresh() async {
    if (_refreshCompleter != null) {
      return _refreshCompleter!.future;
    }
    _refreshCompleter = Completer<bool>();
    try {
      final refreshToken = await _tokenStorage.getRefreshToken();
      if (refreshToken == null || refreshToken.isEmpty) {
        _refreshCompleter!.complete(false);
        return false;
      }

      final activeBase = await _tokenStorage.getApiBaseUrl();
      final refreshDio = Dio(BaseOptions(baseUrl: activeBase));
      final resp = await refreshDio.post<Map<String, dynamic>>(
        '/auth/refresh',
        data: {'refresh_token': refreshToken},
      );
      final data = resp.data;
      if (data == null) {
        _refreshCompleter!.complete(false);
        return false;
      }
      await _tokenStorage.saveTokens(
        accessToken: data['access_token'] as String,
        refreshToken: data['refresh_token'] as String,
      );
      _refreshCompleter!.complete(true);
      return true;
    } catch (_) {
      _refreshCompleter!.complete(false);
      return false;
    } finally {
      _refreshCompleter = null;
    }
  }
}
