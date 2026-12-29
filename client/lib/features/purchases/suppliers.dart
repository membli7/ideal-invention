import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';

final _id = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
);
final _cursor = RegExp(r'^[!-~]{1,512}$');
final _unsafe = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');

bool _name(String text) =>
    text.isNotEmpty &&
    text.trim() == text &&
    text.runes.length <= 120 &&
    !_unsafe.hasMatch(text);

final class Supplier {
  const Supplier._(this.shopId, this.id, this.name);
  final String shopId, id, name;
}

final class SupplierPage {
  const SupplierPage._(this.items, this.next);
  final List<Supplier> items;
  final String? next;
}

final class SupplierQuery {
  const SupplierQuery(this.shop, {this.term, this.cursor});
  final String shop;
  final String? term, cursor;

  Future<SupplierPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    final search = term;
    if (!_id.hasMatch(shop) || (search != null && !_name(search)))
      throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shop/suppliers',
      cursor: cursor,
      access: access,
      limit: 131072,
      filters: {if (search != null) 'q': search},
      decode: (bytes, previous, headers) {
        final Object? page = jsonDecode(utf8.decode(bytes));
        if (page case {'suppliers': List<Object?> rows, 'next': String? next}
            when page.length == 2 && rows.length <= 50) {
          if (next != null &&
              (next == previous || rows.isEmpty || !_cursor.hasMatch(next)))
            throw const AuthFailure();
          final seen = <String>{};
          final items = <Supplier>[];
          for (final row in rows) {
            if (row case {'id': String id, 'name': String name}
                when row.length == 2 &&
                    _id.hasMatch(id) &&
                    _name(name) &&
                    seen.add(id)) {
              items.add(Supplier._(shop, id, name));
            } else {
              throw const AuthFailure();
            }
          }
          return SupplierPage._(List.unmodifiable(items), next);
        }
        throw const AuthFailure();
      },
    );
  }
}

final class SupplierWrite {
  SupplierWrite._(this.path, this.id, String name)
    : data = Map.unmodifiable({'request_id': id, 'name': name});
  final String path, id;
  final Map<String, String> data;

  factory SupplierWrite(String shop, String name) {
    if (!_id.hasMatch(shop) || !_name(name)) throw const FormatException();
    return SupplierWrite._('/shops/$shop/suppliers', const Uuid().v4(), name);
  }
}

final class SupplierDirectory {
  const SupplierDirectory(this.load, this.create);
  final Future<SupplierPage> Function(SupplierQuery) load;
  final Future<void> Function(SupplierWrite) create;
}
