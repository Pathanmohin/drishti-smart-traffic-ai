/// Environment and API configuration for Smart Traffic Web Admin.
class AppConfig {
  AppConfig._();

  static const String appName = 'Drishti • Admin Console';
  static const String departmentTitle = 'Jaipur Traffic Police Command Center';

  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://127.0.0.1:8000/api/v1',
  );
}
