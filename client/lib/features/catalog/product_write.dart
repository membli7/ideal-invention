import 'dart:convert';

import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import 'product_page.dart';

final _shop = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
);
final _amount = RegExp(r'^(0|[1-9][0-9]{0,13})(?:\.([0-9]{1,3}))?$');
final _code = RegExp(r'^[!-~]{0,128}$');
final _unsafe = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');
const _max = 9007199254740991;

String _scaled(String input, int scale, {bool positive = false}) {
  final match = _amount.firstMatch(input);
  if (match == null) throw const FormatException();
  final fraction = match[2] ?? '';
  if (fraction.length > scale) throw const FormatException();
  final digits = match[1]! + fraction.padRight(scale, '0');
  if (digits.length > 16) throw const FormatException();
  final number = int.parse(digits);
  if (number > _max || (positive && number == 0)) throw const FormatException();
  return number.toString();
}

String _label(String value, int bound) {
  if (value.isEmpty ||
      value.trim() != value ||
      value.runes.length > bound ||
      _unsafe.hasMatch(value))
    throw const FormatException();
  return value;
}

/// Keep this same immutable request if the result is uncertain.
final class ProductWrite {
  ProductWrite._(this.path, this.id, this._version, Map<String, String> fields)
    : data = Map.unmodifiable(fields);
  final String path, id;
  final int _version;
  final Map<String, String> data;
  int get status => _version == 1 ? 201 : 200;

  factory ProductWrite.save(
    String shopId, {
    required String nameEn,
    required String nameSw,
    required String barcode,
    required String unit,
    required String price,
    required String reorder,
    ProductSummary? previous,
  }) {
    if (!_code.hasMatch(barcode)) throw const FormatException();
    return ProductWrite._build(shopId, previous, {
      'name_en': _label(nameEn, 120),
      'name_sw': _label(nameSw, 120),
      'unit': _label(unit, 32),
      'barcode': barcode,
      'sell_price_cents': _scaled(price, 2, positive: true),
      'reorder_thousandths': _scaled(reorder, 3),
    });
  }

  factory ProductWrite.archive(String shopId, ProductSummary previous) =>
      ProductWrite._build(shopId, previous, null);

  factory ProductWrite._build(
    String shopId,
    ProductSummary? previous,
    Map<String, String>? values,
  ) {
    if (!_shop.hasMatch(shopId)) throw const FormatException();
    final key = const Uuid().v4();
    final fields = {'request_id': key, ...?values};
    final base = '/shops/$shopId/products';
    if (previous == null) return ProductWrite._(base, key, 1, fields);
    final version = previous.version;
    if (version == null || version >= _max) throw const FormatException();
    final action = values == null ? 'archive' : 'edit';
    return ProductWrite._(
      '$base/${previous.id}/$action',
      previous.id,
      version + 1,
      {...fields, 'version': version.toString()},
    );
  }

  void confirm(List<int> bytes) {
    if (bytes.length > 1024) throw const AuthFailure();
    final Object? value = jsonDecode(utf8.decode(bytes));
    if (value case {'id': String product, 'version': int version}
        when value.length == 2 && product == id && version == _version)
      return;
    throw const AuthFailure();
  }
}
