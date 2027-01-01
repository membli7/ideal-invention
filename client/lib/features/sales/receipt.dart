import 'dart:convert';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'sale_values.dart';

final _integer = RegExp(r'^(0|[1-9][0-9]{0,18})$');
final _stamp = RegExp(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{6})?\+00:00$');
final _control = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');
final _safeInt = BigInt.from(9007199254740991);

BigInt _value(Object? s) {
  if (s is String && _integer.hasMatch(s)) {
    final n = BigInt.parse(s);
    if (n <= maxSaleCents) return n;
  }
  throw const AuthFailure();
}

String _label(Object? s, int limit) {
  if (s is String &&
      s.isNotEmpty &&
      s.trim() == s &&
      s.runes.length <= limit &&
      !_control.hasMatch(s))
    return s;
  throw const AuthFailure();
}

final class ReceiptLine {
  ReceiptLine._(
    this.product,
    this.nameEn,
    this.nameSw,
    this.unit,
    this.thousandths,
    this.price,
    this.discount,
    this.revenue,
  );
  final String product, nameEn, nameSw, unit;
  final int thousandths;
  final BigInt price, discount, revenue;
  static ReceiptLine _parse(Object? row) {
    if (row
        case {
          'product_id': String product,
          'unit': final unit,
          'name_en': final en,
          'name_sw': final sw,
          'quantity_thousandths': final qty,
          'unit_price_cents': final price,
          'discount_cents': final discount,
          'revenue_cents': final revenue,
        }
        when row.length == 8 && saleShopId.hasMatch(product)) {
      final q = _value(qty),
          p = _value(price),
          d = _value(discount),
          r = _value(revenue);
      if (q <= BigInt.zero ||
          q > _safeInt ||
          p <= BigInt.zero ||
          p > _safeInt ||
          (p * q + BigInt.from(500)) ~/ BigInt.from(1000) != r + d)
        throw const AuthFailure();
      return ReceiptLine._(
        product,
        _label(en, 120),
        _label(sw, 120),
        _label(unit, 32),
        q.toInt(),
        p,
        d,
        r,
      );
    }
    throw const AuthFailure();
  }
}

final class SaleReceipt {
  SaleReceipt._(
    this.source,
    this.soldAt,
    this.cash,
    this.mpesa,
    this.credit,
    this.lines,
  );
  final ReceiptQuery source;
  final DateTime soldAt;
  final BigInt cash, mpesa, credit;
  BigInt get total => cash + mpesa + credit;
  final List<ReceiptLine>? lines;
}

final class ReceiptQuery {
  const ReceiptQuery(this.shop, this.id);
  final String shop, id;

  Future<SaleReceipt> read(http.Client client, Uri origin, {String? access}) {
    if (!saleShopId.hasMatch(shop) || !saleShopId.hasMatch(id))
      throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shop/sales/receipts/$id',
      cursor: null,
      access: access,
      limit: 524288,
      decode: (raw, _, _) => _parse(jsonDecode(utf8.decode(raw))),
    );
  }

  SaleReceipt _parse(Object? data) {
    if (data
        case {
          'id': final key,
          'kind': final kind,
          'sold_at': String stamp,
          'lines': final rows,
          'cash_cents': final notes,
          'mpesa_cents': final mobile,
          'total_cents': final amount,
        }
        when key == id && _stamp.hasMatch(stamp)) {
      final hasCredit = data.containsKey('credit_cents');
      if (data.length != (hasCredit ? 8 : 7)) throw const AuthFailure();
      final credit = hasCredit ? _value(data['credit_cents']) : BigInt.zero;
      final itemCredit = kind == 'item_credit';
      if ((itemCredit && !hasCredit) ||
          (hasCredit &&
              (credit == BigInt.zero || (!itemCredit && kind != 'amount')))) {
        throw const AuthFailure();
      }
      final date = DateTime.parse(stamp);
      final cash = _value(notes),
          mpesa = _value(mobile),
          total = _value(amount);
      if (date.toIso8601String().substring(0, 19) != stamp.substring(0, 19) ||
          cash + mpesa + credit != total ||
          total == BigInt.zero)
        throw const AuthFailure();
      if (kind == 'items' && rows == null)
        return SaleReceipt._(this, date, cash, mpesa, credit, null);
      if (rows is! List<Object?> || rows.length > 100)
        throw const AuthFailure();
      if (kind == 'amount' && rows.isEmpty)
        return SaleReceipt._(this, date, cash, mpesa, credit, const []);
      final lines = List<ReceiptLine>.unmodifiable(
        rows.map(ReceiptLine._parse),
      );
      if ((!itemCredit && kind != 'items') ||
          lines.map((r) => r.product).toSet().length != lines.length ||
          lines.fold<BigInt>(BigInt.zero, (sum, r) => sum + r.revenue) != total)
        throw const AuthFailure();
      return SaleReceipt._(this, date, cash, mpesa, credit, lines);
    }
    throw const AuthFailure();
  }
}
