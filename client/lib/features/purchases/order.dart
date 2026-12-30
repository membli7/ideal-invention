import 'dart:convert';

import 'package:uuid/uuid.dart';

import 'stock_page.dart';
import 'suppliers.dart';

final _decimal = RegExp(r'^(0|[1-9][0-9]{0,13})(?:\.([0-9]{1,3}))?$');

BigInt _scaled(String value, int places) {
  final match = _decimal.firstMatch(value);
  if (match == null) throw const FormatException();
  final fraction = match[2] ?? '';
  if (fraction.length > places) throw const FormatException();
  final amount = BigInt.parse(match[1]! + fraction.padRight(places, '0'));
  if (amount > BigInt.from(9007199254740991)) throw const FormatException();
  return amount;
}

final class OrderLine {
  OrderLine(this.item, String quantity, String lineCost)
    : thousandths = _scaled(quantity, 3),
      cents = _scaled(lineCost, 2) {
    if (item.sequence == null || thousandths == BigInt.zero) {
      throw const FormatException();
    }
  }

  final StockItem item;
  final BigInt thousandths, cents;

  Map<String, String> _encode() => Map.unmodifiable({
    'product_id': item.id,
    'unit': item.unit,
    'quantity_thousandths': thousandths.toString(),
    'cost_cents': cents.toString(),
  });
}

enum OrderAction { purchase, receive, reverse }

/// Preserve the same operation and payload until its reply is confirmed.
final class OrderRequest {
  OrderRequest._(
    this.shopId,
    this.action,
    this.totalCents,
    Map<String, Object> fields,
  ) {
    data = Map.unmodifiable({'request_id': id, ...fields});
    if (utf8.encode(jsonEncode(data)).length > 65536)
      throw const FormatException();
  }

  final String shopId;
  final OrderAction action;
  final String id = const Uuid().v4();
  final BigInt totalCents;
  late final Map<String, Object> data;

  String get path =>
      '/shops/$shopId/${switch (action) {
        OrderAction.purchase => "purchases",
        OrderAction.receive => "receipts-of-stock",
        OrderAction.reverse => "receipt-reversals",
      }}';

  factory OrderRequest.purchase(List<OrderLine> rows, {Supplier? supplier}) {
    if (rows.isEmpty || rows.length > 100) throw const FormatException();
    final shop = rows.first.item.shopId;
    if (supplier != null && supplier.shopId != shop)
      throw const FormatException();
    final seen = <String>{};
    var total = BigInt.zero;
    for (final line in rows) {
      if (line.item.shopId != shop || !seen.add(line.item.id))
        throw const FormatException();
      total += line.cents;
    }
    return OrderRequest._(shop, OrderAction.purchase, total, {
      'supplier_id': supplier?.id ?? '',
      'lines': List<Map<String, String>>.unmodifiable(
        rows.map((line) => line._encode()),
      ),
    });
  }

  OrderRequest receipt() {
    if (action != OrderAction.purchase) throw StateError(action.name);
    return OrderRequest._(shopId, OrderAction.receive, totalCents, {
      'purchase_id': id,
    });
  }

  OrderRequest reversal() {
    if (action != OrderAction.receive) throw StateError(action.name);
    return OrderRequest._(shopId, OrderAction.reverse, totalCents, {
      'receipt_id': id,
    });
  }
}
