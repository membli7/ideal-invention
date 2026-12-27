import 'dart:convert';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';

import 'read_page.dart';

export 'read_page.dart' show ShopOffline;

final class ShopPage {
  ShopPage._(this.names, this.ids, this.next);
  final List<String> names, ids;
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
      return ShopPage._(List.unmodifiable(names), List.unmodifiable(ids), next);
    }
    throw const AuthFailure();
  }

  /// Both callers supply their validated origin. A cursor cannot select a URL.
  static Future<ShopPage> read(
    http.Client client,
    Uri origin,
    String? cursor, {
    String? access,
  }) => readPage(
    client,
    origin,
    path: '/shops',
    cursor: cursor,
    access: access,
    limit: 131072,
    decode: (bytes, previous, _) => _decode(bytes, previous),
  );
}
