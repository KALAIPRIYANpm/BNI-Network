import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'config.dart';
import 'util.dart';

/// App-wide state: brand config from the server, login token and the current member.
class AppState extends ChangeNotifier {
  AppState() {
    api = Api(AppConfig.apiBaseUrl, token: () => _token, onUnauthorized: () => logout());
  }

  late final Api api;
  Map<String, dynamic> config = {'brand_name': AppConfig.appName, 'primary_color': '#1F3864', 'accent_color': '#F2A900'};
  Map<String, dynamic>? user;
  String? _token;
  bool ready = false;
  String? startupError;

  bool get loggedIn => _token != null && user != null;
  String get brandName => (config['brand_name'] ?? AppConfig.appName).toString();
  Color get primary => hexColor(config['primary_color'], const Color(0xFF1F3864));
  Color get accent => hexColor(config['accent_color'], const Color(0xFFF2A900));
  String get currency => (config['currency_symbol'] ?? '₹').toString();
  String? get logoUrl {
    final l = (config['logo_url'] ?? '').toString();
    if (l.isEmpty) return null;
    return l.startsWith('http') ? l : '${AppConfig.apiBaseUrl}$l';
  }

  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    _token = prefs.getString('token');
    try {
      config = Map<String, dynamic>.from(await api.get('/api/config') as Map);
      startupError = null;
    } on ApiException catch (e) {
      startupError = e.message;
    }
    if (_token != null) {
      try {
        await refreshUser();
      } on ApiException catch (e) {
        if (e.status == 401) await _clearToken();
      }
    }
    ready = true;
    notifyListeners();
  }

  Future<void> refreshUser() async {
    user = Map<String, dynamic>.from(await api.get('/api/me') as Map);
    notifyListeners();
  }

  /// Returns the development code when the server runs in OTP dev mode.
  Future<String?> requestOtp(String phone) async {
    final r = await api.post('/api/auth/otp/request', {'phone': phone}) as Map;
    return r['dev_otp']?.toString();
  }

  Future<void> verifyOtp(String phone, String code) async {
    final r = await api.post('/api/auth/otp/verify', {'phone': phone, 'code': code}) as Map;
    await _saveToken(r['token'] as String);
  }

  /// Log in with the mobile number and the password given by the chapter admin.
  Future<void> passwordLogin(String phone, String password) async {
    final r = await api.post('/api/auth/password-login', {'phone': phone, 'password': password}) as Map;
    await _saveToken(r['token'] as String);
  }

  /// Whether the server can send SMS login codes (otherwise members log in with a password).
  bool get otpLogin => config['otp_login'] == true;

  Future<void> _saveToken(String token) async {
    _token = token;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('token', token);
    await refreshUser();
  }

  Future<void> logout() async {
    await _clearToken();
    user = null;
    notifyListeners();
  }

  Future<void> _clearToken() async {
    _token = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('token');
  }
}
