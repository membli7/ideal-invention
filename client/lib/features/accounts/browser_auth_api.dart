import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'browser_cookie_stub.dart'
    if (dart.library.js_interop) 'browser_cookie_web.dart';
import 'login_challenge.dart';

export 'login_challenge.dart';

/// Browser fetch owns the session cookie. The app only supplies Django's
/// CSRF header, using a fresh read after bootstrap on every write.
final class BrowserAuthApi {
  factory BrowserAuthApi.current() {
    if (!kIsWeb || Uri.base.scheme != 'https') throw const AuthFailure();
    return BrowserAuthApi(
      Uri.parse(Uri.base.origin),
      http.Client(),
      () => browserCookies,
    );
  }

  @visibleForTesting
  BrowserAuthApi(this._origin, this._client, this._cookies) {
    if (_origin.scheme != 'https' ||
        _origin.host.isEmpty ||
        _origin.userInfo.isNotEmpty ||
        _origin.hasQuery ||
        _origin.hasFragment ||
        !{'', '/'}.contains(_origin.path)) {
      throw ArgumentError();
    }
  }

  final Uri _origin;
  final http.Client _client;
  final String Function() _cookies;
  bool _closed = false;
  bool _busy = false;

  void close() {
    if (_closed) return;
    _closed = true;
    _client.close();
  }

  Future<void> request(LoginChallenge challenge) =>
      _post('/auth/otp/request', challenge.requestBody, 202);

  Future<void> verify(LoginChallenge challenge, String code) async {
    await _post('/auth/otp/verify', challenge.verificationBody(code), 204);
  }

  Future<void> logout() => _post('/auth/logout', {}, 204);

  String _csrf() {
    const prefix = 'csrftoken=';
    final String jar;
    try {
      jar = _cookies();
    } catch (_) {
      // The browser may throw a script error when storage is blocked.
      throw const AuthFailure();
    }
    final values = jar
        .split(';')
        .map((item) => item.trim())
        .where((item) => item.startsWith(prefix));
    if (values.length != 1) throw const AuthFailure();
    final token = values.single.substring(prefix.length);
    if (!RegExp(r'^[A-Za-z0-9]{32}$').hasMatch(token))
      throw const AuthFailure();
    return token;
  }

  Future<void> _post(String path, Map<String, String> data, int status) async {
    if (_closed || _busy) throw const AuthFailure();
    _busy = true;
    try {
      await _send('/auth/csrf', 204);
      await _send(path, status, data);
    } on AuthFailure {
      rethrow;
    } on Exception {
      throw const AuthFailure();
    } finally {
      _busy = false;
    }
  }

  Future<void> _send(
    String path,
    int status, [
    Map<String, String>? data,
  ]) async {
    if (_closed) throw const AuthFailure();
    final abort = Completer<void>();
    final req = http.AbortableRequest(
      data == null ? 'GET' : 'POST',
      _origin.resolve(path),
      abortTrigger: abort.future,
    )..followRedirects = false;
    if (data != null) {
      req.headers['x-csrftoken'] = _csrf();
      req.headers['content-type'] = 'application/json';
      req.bodyBytes = utf8.encode(jsonEncode(data));
    }
    Future<void> receive() async {
      final result = await _client.send(req);
      if (result.statusCode != status) throw AuthFailure(result.statusCode);
      await for (final chunk in result.stream) {
        if (chunk.isNotEmpty) throw const AuthFailure();
      }
      if (_closed) throw const AuthFailure();
    }

    try {
      await receive().timeout(const Duration(seconds: 15));
    } finally {
      abort.complete();
    }
  }
}
