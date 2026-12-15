import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiException implements Exception {
  ApiException(this.message, [this.status = 0]);
  final String message;
  final int status;

  @override
  String toString() => message;
}

/// Small JSON client for the platform API.
class Api {
  Api(this.baseUrl, {required this.token, this.onUnauthorized});

  final String baseUrl;
  final String? Function() token;
  final void Function()? onUnauthorized;

  Future<dynamic> get(String path) => _send('GET', path);
  Future<dynamic> post(String path, [Map<String, dynamic>? body]) => _send('POST', path, body);
  Future<dynamic> patch(String path, Map<String, dynamic> body) => _send('PATCH', path, body);

  Future<dynamic> _send(String method, String path, [Map<String, dynamic>? body]) async {
    final uri = Uri.parse('$baseUrl$path');
    final headers = <String, String>{'Accept': 'application/json'};
    final t = token();
    if (t != null) headers['Authorization'] = 'Bearer $t';
    if (body != null) headers['Content-Type'] = 'application/json';

    final http.Response resp;
    try {
      final req = http.Request(method, uri)..headers.addAll(headers);
      if (body != null) req.body = jsonEncode(body);
      resp = await http.Response.fromStream(await req.send().timeout(const Duration(seconds: 20)));
    } on TimeoutException {
      throw ApiException('The server took too long. Check your internet and try again.');
    } catch (_) {
      throw ApiException('Could not connect. Check your internet and try again.');
    }

    dynamic data;
    if (resp.body.isNotEmpty) {
      try {
        data = jsonDecode(utf8.decode(resp.bodyBytes));
      } catch (_) {
        data = null;
      }
    }
    if (resp.statusCode == 401 && t != null) onUnauthorized?.call();
    if (resp.statusCode >= 400) {
      final msg = data is Map && data['error'] != null ? data['error'].toString() : 'Something went wrong (${resp.statusCode})';
      throw ApiException(msg, resp.statusCode);
    }
    return data;
  }
}
