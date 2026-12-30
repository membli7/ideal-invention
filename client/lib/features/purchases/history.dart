part of 'order.dart';

final _id = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
);
final _digits = RegExp(r'^(0|[1-9][0-9]{0,15})$');
final _unsafe = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');
final _cursor = RegExp(r'^[!-~]{1,512}$');
final _utc = RegExp(
  r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{6})?Z$',
);

String _label(String value, int max) {
  if (value.trim() != value ||
      value.isEmpty ||
      value.runes.length > max ||
      _unsafe.hasMatch(value))
    throw const AuthFailure();
  return value;
}

BigInt _amount(String raw) {
  if (!_digits.hasMatch(raw)) throw const AuthFailure();
  final result = BigInt.parse(raw);
  if (result > BigInt.from(9007199254740991)) throw const AuthFailure();
  return result;
}

final class HistoryLine {
  const HistoryLine._(
    this.product,
    this.nameEn,
    this.nameSw,
    this.unit,
    this.thousandths,
    this.cents,
  );
  final String product, nameEn, nameSw, unit;
  final int thousandths;
  final BigInt cents;
  static HistoryLine _parse(Object? row) {
    if (row
        case {
          'product_id': String id,
          'name_en': String en,
          'name_sw': String sw,
          'unit': String unit,
          'quantity_thousandths': String quantity,
          'cost_cents': String cents,
        }
        when row.length == 6 && _id.hasMatch(id) && quantity != '0') {
      return HistoryLine._(
        id,
        _label(en, 120),
        _label(sw, 120),
        _label(unit, 32),
        _amount(quantity).toInt(),
        _amount(cents),
      );
    }
    throw const AuthFailure();
  }
}

final class PastPurchase {
  const PastPurchase._(
    this.id,
    this.createdAt,
    this.supplier,
    this.lines,
    this.latest,
  );
  final String id;
  final DateTime createdAt;
  final String? supplier;
  final List<HistoryLine> lines;
  final OrderRecord latest;

  static PastPurchase _parse(String shop, Object? row) {
    if (row
        case {
          'id': String id,
          'created_at': String stamp,
          'supplier': String? supplier,
          'lines': List<Object?> items,
          'total_cents': String total,
          'assignment_id': String? assignment,
          'receipt_id': String? receipt,
          'reversed': bool reversed,
        }
        when row.length == 8 &&
            _id.hasMatch(id) &&
            _utc.hasMatch(stamp) &&
            (assignment == null || _id.hasMatch(assignment)) &&
            (receipt == null ? !reversed : _id.hasMatch(receipt)) &&
            items.isNotEmpty &&
            items.length <= 100) {
      final date = DateTime.parse(stamp);
      // Only seconds are displayed. The signed server cursor determines order.
      if (date.toIso8601String().substring(0, 19) != stamp.substring(0, 19))
        throw const AuthFailure();
      final lines = List<HistoryLine>.unmodifiable(
        items.map(HistoryLine._parse),
      );
      final cents = lines.fold(BigInt.zero, (sum, line) => sum + line.cents);
      if (lines.map((line) => line.product).toSet().length != lines.length ||
          cents.toString() != total)
        throw const AuthFailure();
      final action = reversed
          ? OrderAction.reverse
          : receipt != null
          ? OrderAction.receive
          : OrderAction.purchase;
      return PastPurchase._(
        id,
        date,
        supplier == null ? null : _label(supplier, 120),
        lines,
        OrderRecord._(
          shop,
          receipt ?? id,
          action,
          cents,
          assignmentId: assignment,
        ),
      );
    }
    throw const AuthFailure();
  }
}

final class HistoryPage {
  const HistoryPage._(this.orders, this.next);
  final List<PastPurchase> orders;
  final String? next;
}

final class HistoryQuery {
  const HistoryQuery(this.shop, {this.cursor});
  final String shop;
  final String? cursor;

  Future<HistoryPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    if (!_id.hasMatch(shop)) throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shop/purchase-history',
      cursor: cursor,
      access: access,
      // Five orders of 100 lines, including JSON-escaped bilingual labels.
      limit: 2097152,
      decode: (bytes, previous, headers) {
        final Object? page = jsonDecode(utf8.decode(bytes));
        if (page case {'purchases': List<Object?> rows, 'next': String? next}
            when page.length == 2 && rows.length <= 5) {
          if (next != null &&
              (next == previous || rows.isEmpty || !_cursor.hasMatch(next)))
            throw const AuthFailure();
          final orders = List<PastPurchase>.unmodifiable(
            rows.map((row) => PastPurchase._parse(shop, row)),
          );
          if (orders.map((order) => order.id).toSet().length == orders.length)
            return HistoryPage._(orders, next);
        }
        throw const AuthFailure();
      },
    );
  }
}
