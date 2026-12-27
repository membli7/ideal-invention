import 'dart:convert';

final class InvalidProductPage implements Exception {
  const InvalidProductPage();
}

const _maximum = 9007199254740991;
final _uuid = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
);
final _unsafe = RegExp(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]');
final _digits = RegExp(r'^(0|[1-9][0-9]{0,15})$');
final _code = RegExp(r'^[!-~]{0,128}$');
final _cursor = RegExp(r'^[!-~]{1,512}$');

int _number(Object? value, {required int minimum}) {
  if (value is String && _digits.hasMatch(value)) {
    final parsed = int.tryParse(value);
    if (parsed != null && parsed >= minimum && parsed <= _maximum) {
      return parsed;
    }
  }
  throw const InvalidProductPage();
}

String _label(Object? value, int limit) {
  if (value is String &&
      value.isNotEmpty &&
      value.trim() == value &&
      value.runes.length <= limit &&
      !_unsafe.hasMatch(value)) {
    return value;
  }
  throw const InvalidProductPage();
}

final class ProductSummary {
  const ProductSummary._(
    this.id,
    this.nameEn,
    this.nameSw,
    this.unit,
    this.barcode,
    this.sellPriceCents,
    this.reorderThousandths,
    this.version,
  );
  final String id, nameEn, nameSw, unit, barcode;
  final int sellPriceCents;
  final int? reorderThousandths, version;

  static ProductSummary _parse(Object? row) {
    if (row
        case {
          'id': String id,
          'name_en': final en,
          'name_sw': final sw,
          'unit': final unit,
          'barcode': String barcode,
          'sell_price_cents': final price,
        }
        when _uuid.hasMatch(id) && _code.hasMatch(barcode)) {
      int? level;
      int? version;
      if (row.length == 8 && row['version'] is int) {
        version = row['version'] as int;
        if (version < 1 || version > _maximum) throw const InvalidProductPage();
        level = _number(row['reorder_thousandths'], minimum: 0);
      } else if (row.length != 6) {
        throw const InvalidProductPage();
      }
      return ProductSummary._(
        id,
        _label(en, 120),
        _label(sw, 120),
        _label(unit, 32),
        barcode,
        _number(price, minimum: 1),
        level,
        version,
      );
    }
    throw const InvalidProductPage();
  }
}

final class ProductPage {
  const ProductPage._(this.products, this.next, this.canManage);
  final bool canManage;
  final List<ProductSummary> products;
  final String? next;
  static const maxBytes = 262144;

  static ProductPage decode(
    List<int> bytes,
    String? previous, {
    String? managementHint,
  }) {
    if (bytes.length > maxBytes) throw const InvalidProductPage();
    final Object? page;
    try {
      page = jsonDecode(utf8.decode(bytes));
    } on FormatException {
      throw const InvalidProductPage();
    }
    if (page case {'products': List<Object?> rows, 'next': String? next}
        when page.length == 2 && rows.length <= 50) {
      if (next != null &&
          (next == previous || rows.isEmpty || !_cursor.hasMatch(next))) {
        throw const InvalidProductPage();
      }
      final products = <ProductSummary>[];
      final ids = <String>{};
      for (final row in rows) {
        final product = ProductSummary._parse(row);
        if (!ids.add(product.id) ||
            (products.isNotEmpty &&
                (products.first.version == null) !=
                    (product.version == null))) {
          throw const InvalidProductPage();
        }
        products.add(product);
      }
      // Default to read-only for older servers and inconsistent projections.
      final canManage =
          managementHint == '1' &&
          (products.isEmpty || products.first.version != null);
      return ProductPage._(List.unmodifiable(products), next, canManage);
    }
    throw const InvalidProductPage();
  }
}

/// CSV preview uses the same six input fields without an ID or version.
void validatePreviewFields(Map<String, String> fields) {
  try {
    _label(fields['name_en'], 120);
    _label(fields['name_sw'], 120);
    _label(fields['unit'], 32);
    _number(fields['sell_price_cents'], minimum: 1);
    _number(fields['reorder_thousandths'], minimum: 0);
    final code = fields['barcode'];
    if (fields.length != 6 || code == null || !_code.hasMatch(code))
      throw const FormatException();
  } on InvalidProductPage {
    throw const FormatException();
  }
}
