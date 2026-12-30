import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';

final _id = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
);
final _digits = RegExp(r'^[1-9][0-9]{0,15}$');
final _unsafe = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');
final _cursor = RegExp(r'^[!-~]{1,512}$');

final class DeliveryItem {
  const DeliveryItem._(this.product, this.unit, this.thousandths);
  final String product, unit;
  final int thousandths;

  static DeliveryItem _parse(Object? raw) {
    if (raw
        case {
          'product_id': String product,
          'unit': String unit,
          'quantity_thousandths': String quantity,
        }
        when raw.length == 3 &&
            _id.hasMatch(product) &&
            _digits.hasMatch(quantity) &&
            unit.isNotEmpty &&
            unit.trim() == unit &&
            unit.runes.length <= 32 &&
            !_unsafe.hasMatch(unit)) {
      final amount = BigInt.parse(quantity);
      if (amount <= BigInt.from(9007199254740991))
        return DeliveryItem._(product, unit, amount.toInt());
    }
    throw const AuthFailure();
  }
}

final class DeliveryReceipt {
  DeliveryReceipt._(
    String shop,
    String assignment,
    Map<String, String> quantities,
  ) : path = '/shops/$shop/receipts-of-stock' {
    data = Map.unmodifiable({
      'request_id': id,
      'assignment_id': assignment,
      'quantities': Map<String, String>.unmodifiable(quantities),
    });
  }
  final String path;
  final id = const Uuid().v4();
  late final Map<String, Object> data;
}

final class Delivery {
  const Delivery._(this.shopId, this.id, this.items, this.confirmedByMe);
  final String shopId, id;
  final List<DeliveryItem> items;
  // Historical submission only. Current receipt eligibility is checked server-side.
  final bool confirmedByMe;

  static Delivery _parse(String shop, Object? row) {
    if (row
        case {
          'id': String id,
          'confirmed_by_me': bool done,
          'items': List<Object?> lines,
        }
        when row.length == 3 &&
            _id.hasMatch(id) &&
            lines.isNotEmpty &&
            lines.length <= 100) {
      final items = List<DeliveryItem>.unmodifiable(
        lines.map(DeliveryItem._parse),
      );
      if (items.map((item) => item.product).toSet().length == items.length) {
        return Delivery._(shop, id, items, done);
      }
    }
    throw const AuthFailure();
  }

  DeliveryReceipt confirm(Map<String, int> counted) {
    if (confirmedByMe) throw StateError(id);
    if (counted.length != items.length) throw const FormatException();
    final quantities = <String, String>{};
    for (final item in items) {
      if (counted[item.product] != item.thousandths)
        throw const FormatException();
      quantities[item.product] = item.thousandths.toString();
    }
    return DeliveryReceipt._(shopId, id, quantities);
  }
}

final class DeliveryPage {
  const DeliveryPage._(this.deliveries, this.next);
  final List<Delivery> deliveries;
  final String? next;
}

final class DeliveryQuery {
  const DeliveryQuery(this.shop, {this.cursor});
  final String shop;
  final String? cursor;

  Future<DeliveryPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    if (!_id.hasMatch(shop)) throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shop/deliveries',
      cursor: cursor,
      access: access,
      // Up to 1,000 items. A 32-character unit may contain escaped Unicode.
      limit: 524288,
      decode: (bytes, previous, headers) {
        final Object? page = jsonDecode(utf8.decode(bytes));
        if (page case {'deliveries': List<Object?> rows, 'next': String? next}
            when page.length == 2 && rows.length <= 10) {
          if (next != null &&
              (next == previous || rows.isEmpty || !_cursor.hasMatch(next)))
            throw const AuthFailure();
          final deliveries = List<Delivery>.unmodifiable(
            rows.map((row) => Delivery._parse(shop, row)),
          );
          if (deliveries.map((entry) => entry.id).toSet().length == rows.length)
            return DeliveryPage._(deliveries, next);
        }
        throw const AuthFailure();
      },
    );
  }
}

final class DeliveryInbox {
  const DeliveryInbox(this.load, this.receive);
  final Future<DeliveryPage> Function(DeliveryQuery) load;
  final Future<void> Function(DeliveryReceipt) receive;
}
