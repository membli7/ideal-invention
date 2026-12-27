import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';

/// A failed connection is not proof of an empty shop list.
final class ShopOffline implements Exception {
  const ShopOffline();
}

final class ShopPage {
  ShopPage._(this.names, this.next);
  final List<String> names;
  final String? next;

  static final _uuid = RegExp(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
  );
  static final _cursor = RegExp(r'^[!-~]{1,512}$');
  static final _controls = RegExp(
    r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',
  );

  static ShopPage _decode(List<int> bytes, String? previous) {
    final Object? value = jsonDecode(utf8.decode(bytes));
    if (value case {'shops': List<Object?> rows, 'next': String? next}
        when value.length == 2 && rows.length <= 50) {
      if (next != null &&
          (rows.isEmpty || next == previous || !_cursor.hasMatch(next))) {
        throw const AuthFailure();
      }
      final names = <String>[];
      final ids = <String>{};
      for (final row in rows) {
        if (row case {'id': String id, 'name': String name}
            when row.length == 2 &&
                _uuid.hasMatch(id) &&
                ids.add(id) &&
                name.isNotEmpty &&
                name.trim() == name &&
                name.runes.length <= 120 &&
                !_controls.hasMatch(name)) {
          names.add(name);
        } else {
          throw const AuthFailure();
        }
      }
      return ShopPage._(List.unmodifiable(names), next);
    }
    throw const AuthFailure();
  }

  /// Both callers supply their validated origin. A cursor cannot select a URL.
  static Future<ShopPage> read(
    http.Client client,
    Uri origin,
    String? cursor, {
    String? access,
  }) async {
    if (origin.scheme != 'https' ||
        origin.host.isEmpty ||
        origin.userInfo.isNotEmpty ||
        (cursor != null && !_cursor.hasMatch(cursor))) {
      throw const AuthFailure();
    }
    final target = origin
        .resolve('/shops')
        .replace(queryParameters: cursor == null ? null : {'cursor': cursor});
    final abort = Completer<void>();
    final request = http.AbortableRequest(
      'GET',
      target,
      abortTrigger: abort.future,
    )..followRedirects = false;
    if (access != null) request.headers['authorization'] = 'Bearer $access';

    Future<ShopPage> receive() async {
      final response = await client.send(request);
      if (response.statusCode != 200) throw AuthFailure(response.statusCode);
      if (response.headers['content-type']?.split(';').first.trim() !=
          'application/json') {
        throw const AuthFailure();
      }
      final bytes = <int>[];
      await for (final chunk in response.stream) {
        if (bytes.length + chunk.length > 131072) throw const AuthFailure();
        bytes.addAll(chunk);
      }
      return _decode(bytes, cursor);
    }

    try {
      return await receive().timeout(const Duration(seconds: 15));
    } on TimeoutException {
      throw const ShopOffline();
    } on http.ClientException {
      throw const ShopOffline();
    } on AuthFailure {
      rethrow;
    } on Exception {
      throw const AuthFailure();
    } finally {
      abort.complete();
    }
  }
}
