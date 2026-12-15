/// Build-time settings. Pass them when building, for example:
///   flutter build apk --dart-define=API_BASE_URL=https://api.yourbrand.in --dart-define=APP_NAME="Your Brand"
/// Everything else (colours, logo, fees) is loaded at runtime from /api/config,
/// so one build can be rebranded from the admin panel.
class AppConfig {
  static const apiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://10.0.2.2:5000');
  static const appName = String.fromEnvironment('APP_NAME', defaultValue: 'Network');
}
