import 'dart:convert';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';

final _uuid = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
);
final _digits = RegExp(r'^(0|[1-9][0-9]{0,18})$');
final _cursor = RegExp(r'^[!-~]{1,512}$');
final _unsafe = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');
final _maxBig = BigInt.parse('9223372036854775807');

BigInt _unsigned(Object? raw) {
  if (raw is String && _digits.hasMatch(raw)) {
    final n = BigInt.parse(raw);
    if (n <= _maxBig) return n;
  }
  throw const AuthFailure();
}

int _number(Object? raw) {
  final n = _unsigned(raw);
  if (n > BigInt.from(9007199254740991)) throw const AuthFailure();
  return n.toInt();
}

String _label(Object? raw, int max) {
  if (raw is String &&
      raw.isNotEmpty &&
      raw.trim() == raw &&
      raw.runes.length <= max &&
      !_unsafe.hasMatch(raw))
    return raw;
  throw const AuthFailure();
}

final class StockItem {
  const StockItem._(
    this.shopId,
    this.id,
    this.nameEn,
    this.nameSw,
    this.unit,
    this.sellPriceCents,
    this.quantityThousandths,
    this.sequence,
    this.reorderThousandths,
    this.valueCents,
  );
  final String shopId, id, nameEn, nameSw, unit;
  final int sellPriceCents, quantityThousandths;
  final String? sequence;
  final int? reorderThousandths;
  // A sum of line costs can exceed JavaScript's exact integer range.
  final BigInt? valueCents;

  static StockItem _parse(Object? row, bool owner, String shopId) {
    if (row
        case {
          'id': String id,
          'name_en': final en,
          'name_sw': final sw,
          'unit': final unit,
          'sell_price_cents': final price,
          'quantity_thousandths': String raw,
          'negative': bool negative,
        }
        when _uuid.hasMatch(id) && row.length == (owner ? 10 : 7)) {
      final quantity = negative && raw.startsWith('-')
          ? -_number(raw.substring(1))
          : _number(raw);
      final sell = _number(price);
      if ((quantity < 0) != negative || sell == 0) throw const AuthFailure();
      String? sequence;
      int? reorder;
      BigInt? cents;
      if (owner) {
        sequence = _unsigned(row['sequence']).toString();
        reorder = _number(row['reorder_thousandths']);
        if (!row.containsKey('value_cents')) throw const AuthFailure();
        if (row['value_cents'] != null) cents = _unsigned(row['value_cents']);
        if ((quantity < 0 && cents != null) ||
            (quantity == 0 && cents != BigInt.zero) ||
            (sequence == '0' && quantity != 0))
          throw const AuthFailure();
      }
      return StockItem._(
        shopId,
        id,
        _label(en, 120),
        _label(sw, 120),
        _label(unit, 32),
        sell,
        quantity,
        sequence,
        reorder,
        cents,
      );
    }
    throw const AuthFailure();
  }
}

final class StockPage {
  const StockPage._(this.stock, this.next);
  final List<StockItem> stock;
  final String? next;
}

final class StockQuery {
  const StockQuery(
    this.shopId, {
    required this.owner,
    this.low = false,
    this.cursor,
  });
  final String shopId;
  final bool owner, low;
  final String? cursor;

  Future<StockPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    if (!_uuid.hasMatch(shopId) || (low && !owner)) throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shopId/stock',
      filters: {if (low) 'low': '1'},
      cursor: cursor,
      access: access,
      limit: 262144,
      decode: (bytes, previous, headers) {
        final Object? page = jsonDecode(utf8.decode(bytes));
        if (page case {'stock': List<Object?> rows, 'next': String? next}
            when page.length == 2 && rows.length <= 50) {
          if (next != null &&
              (rows.isEmpty || next == previous || !_cursor.hasMatch(next)))
            throw const AuthFailure();
          final items = <StockItem>[];
          final ids = <String>{};
          for (final row in rows) {
            final item = StockItem._parse(row, owner, shopId);
            if (!ids.add(item.id) ||
                (low && item.quantityThousandths > item.reorderThousandths!))
              throw const AuthFailure();
            items.add(item);
          }
          return StockPage._(List.unmodifiable(items), next);
        }
        throw const AuthFailure();
      },
    );
  }
}
