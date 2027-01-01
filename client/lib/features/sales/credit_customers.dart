import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';

import 'sale_values.dart';

final _cursor = RegExp(r'^[!-~]{1,512}$');
// Match printable Unicode excluding controls and non-ASCII separators.
final _unsafe = RegExp(r'(?! )[\p{C}\p{Z}]', unicode: true);

bool _label(String text) =>
    text.isNotEmpty &&
    text.trim() == text &&
    text.runes.length <= 120 &&
    !_unsafe.hasMatch(text);

final class Customer {
  const Customer._(this.shopId, this.id, this.label);
  final String shopId, id, label;
}

final class CustomerPage {
  const CustomerPage._(this.items, this.next);
  final List<Customer> items;
  final String? next;
}

final class CustomerQuery {
  const CustomerQuery(this.shop, {this.cursor});
  final String shop;
  final String? cursor;

  Future<CustomerPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    if (!saleShopId.hasMatch(shop)) throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shop/customers',
      cursor: cursor,
      access: access,
      limit: 131072,
      decode: (bytes, previous, headers) {
        final Object? page = jsonDecode(utf8.decode(bytes));
        if (page case {'customers': List<Object?> rows, 'next': String? next}
            when page.length == 2 && rows.length <= 50) {
          if (next != null &&
              (next == previous || rows.isEmpty || !_cursor.hasMatch(next)))
            throw const AuthFailure();
          final seen = <String>{};
          final items = <Customer>[];
          for (final row in rows) {
            if (row case {'id': String id, 'label': String label}
                when row.length == 2 &&
                    saleShopId.hasMatch(id) &&
                    _label(label) &&
                    seen.add(id)) {
              items.add(Customer._(shop, id, label));
            } else {
              throw const AuthFailure();
            }
          }
          return CustomerPage._(List.unmodifiable(items), next);
        }
        throw const AuthFailure();
      },
    );
  }
}

final class CustomerWrite {
  CustomerWrite._(this.path, this.id, String label)
    : data = Map.unmodifiable({'request_id': id, 'label': label});
  final String path, id;
  final Map<String, String> data;

  factory CustomerWrite(String shop, String label) {
    if (!saleShopId.hasMatch(shop) || !_label(label))
      throw const FormatException();
    return CustomerWrite._('/shops/$shop/customers', const Uuid().v4(), label);
  }
}

final class CreditDirectory {
  const CreditDirectory(this.load, this.create);
  final Future<CustomerPage> Function(CustomerQuery) load;
  final Future<void> Function(CustomerWrite) create;
}
