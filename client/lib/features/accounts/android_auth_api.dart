import 'dart:async';
import 'dart:convert';
import 'dart:io' show Cookie;

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import 'android_vault.dart';

/// Reuse this object for a send retry. Generate a fresh one for a resend.
final class LoginChallenge {
  LoginChallenge(this._phone) {
    if (_phone.length > 24 ||
        !RegExp(r'^\+?[0-9]+(?:[ -][0-9]+)*$').hasMatch(_phone) ||
        !RegExp(r'^(?:0|\+?254)[17][0-9]{8}$')
            .hasMatch(_phone.replaceAll(RegExp('[ -]'), ''))) {
      throw const FormatException();
    }
  }
  final String _phone;
  final String _id = const Uuid().v4();

  Map<String, String> get _body => {'phone': _phone, 'request_id': _id};
}

/// Never forward server bodies, platform diagnostics or request data.
final class AuthFailure implements Exception {
  const AuthFailure([this.status]);
  final int? status;
}

/// One Android transport per session. Discard ambiguous grants and create
/// a new client on fresh login. No automatic retries or redirects.
final class AndroidAuthApi {
  AndroidAuthApi(this._origin, this._client) {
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
  bool _mayRotate = true;
  bool _ended = false;

  void close() {
    _ended = true;
    _client.close();
  }

  Future<void> request(LoginChallenge challenge) async {
    await _post('/auth/otp/request', challenge._body, 202);
  }

  Future<AndroidTokens> verify(LoginChallenge challenge, String code) async {
    if (!RegExp(r'^[0-9]{6}$').hasMatch(code)) throw const AuthFailure();
    return _tokens(
      await _post('/auth/android/verify', {
        ...challenge._body,
        'attempt_id': const Uuid().v4(),
        'code': code,
      }, 200),
    );
  }

  Future<AndroidTokens> rotate(AndroidTokens current) async {
    if (!_mayRotate || _ended) throw const AuthFailure();
    // A timeout may mean the server already retired the previous grant.
    _mayRotate = false;
    final next = _tokens(
      await _post('/auth/android/refresh', {}, 200, bearer: current.refresh),
    );
    if (_ended ||
        next.refresh == current.refresh ||
        next.access == current.access) {
      throw const AuthFailure();
    }
    _mayRotate = true;
    return next;
  }

  Future<void> logout(AndroidTokens current) async {
    _ended = true;
    await _post('/auth/android/logout', {}, 204, bearer: current.access);
  }

  AndroidTokens _tokens(http.Response response) {
    try {
      if (response.headers['content-type']?.split(';').first.trim() ==
          'application/json') {
        final value = jsonDecode(utf8.decode(response.bodyBytes));
        if (value case {'access': String access, 'refresh': String refresh}
            when value.length == 2) {
          return AndroidTokens(access, refresh);
        }
      }
    } on FormatException {
      throw const AuthFailure();
    }
    throw const AuthFailure();
  }

  Future<http.Response> _post(
    String path,
    Map<String, String> data,
    int expected, {
    String? bearer,
  }) async {
    try {
      final bootstrap = await _send('GET', '/auth/csrf', 204);
      final cookie = Cookie.fromSetCookieValue(
        bootstrap.headers['set-cookie'] ?? '',
      );
      if (cookie.name != 'csrftoken' ||
          !cookie.secure ||
          cookie.domain != null ||
          cookie.path != '/' ||
          !RegExp(r'^[a-zA-Z0-9]{32}$').hasMatch(cookie.value)) {
        throw const AuthFailure();
      }
      return await _send(
        'POST',
        path,
        expected,
        headers: {
          'origin': _origin.origin,
          'cookie': 'csrftoken=${cookie.value}',
          'x-csrftoken': cookie.value,
          'content-type': 'application/json',
          if (bearer != null) 'authorization': 'Bearer $bearer',
        },
        body: jsonEncode(data),
      );
    } on AuthFailure {
      rethrow;
    } on Exception {
      throw const AuthFailure();
    }
  }

  Future<http.Response> _send(
    String method,
    String path,
    int expected, {
    Map<String, String> headers = const {},
    String? body,
  }) async {
    final stop = Completer<void>();
    final req =
        http.AbortableRequest(
            method,
            _origin.resolve(path),
            abortTrigger: stop.future,
          )
          ..followRedirects = false
          ..headers.addAll(headers);
    if (body != null) req.bodyBytes = utf8.encode(body);
    Future<http.Response> receive() async {
      final response = await _client.send(req);
      final bytes = <int>[];
      await for (final chunk in response.stream) {
        if (bytes.length + chunk.length > 1024) throw const AuthFailure();
        bytes.addAll(chunk);
      }
      if (response.statusCode != expected) {
        throw AuthFailure(response.statusCode);
      }
      return http.Response.bytes(bytes, expected, headers: response.headers);
    }

    try {
      return await receive().timeout(const Duration(seconds: 15));
    } finally {
      stop.complete();
    }
  }
}
