import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';

void main() {
  const row = <String, Object?>{
    'id': '12345678-1234-4234-8234-123456789abc',
    'name_en': 'Tea',
    'name_sw': 'Chai',
    'unit': 'kg',
    'barcode': '00123',
    'sell_price_cents': '9007199254740991',
  };
  const owner = {...row, 'version': 1, 'reorder_thousandths': '3250'};
  ProductPage decode(List<Object?> rows, {String? next, String? previous}) =>
      ProductPage.decode(
        utf8.encode(jsonEncode({'products': rows, 'next': next})),
        previous,
      );
  final invalid = throwsA(isA<InvalidProductPage>());
  test("accept a full page and reject a 51st distinct row", () {
    final rows = List.generate(
      51,
      (i) => {
        ...owner,
        "id": "12345678-1234-4234-8234-${i.toString().padLeft(12, '0')}",
        "reorder_thousandths": "9007199254740991",
      },
    );
    expect(
      decode(rows.take(50).toList()).products.last.reorderThousandths,
      9007199254740991,
    );
    expect(() => decode(rows), invalid);
  });

  test(
    'owner and attendant responses keep exact cents and optional fields',
    () {
      final page = decode([owner], next: 'cursor:2');
      expect(page.next, 'cursor:2');
      final item = page.products.single;
      expect(item.sellPriceCents, 9007199254740991);
      expect(item.reorderThousandths, 3250);
      expect(item.version, 1);
      expect(item.barcode, '00123');
      expect(item.nameEn, 'Tea');
      expect(item.nameSw, 'Chai');
      expect(item.unit, 'kg');
      expect(item.id, row['id']);
      expect(() => page.products.clear(), throwsUnsupportedError);
      final staff = decode([
        {...row, 'barcode': ''},
      ]).products.single;
      expect(staff.reorderThousandths, isNull);
      expect(staff.version, isNull);
      expect(staff.barcode, isEmpty);
      expect(decode([]).products, isEmpty);
    },
  );

  test(
    'invalid counts, numeric formats and partial projections fail closed',
    () {
      for (final price in [
        null,
        0,
        1,
        '0',
        '-1',
        '01',
        ' 12',
        '1.00',
        '2e1',
        '2\n',
        '9007199254740992',
      ]) {
        expect(
          () => decode([
            {...row, 'sell_price_cents': price},
          ]),
          invalid,
        );
      }
      for (final extra in <Map<String, Object?>>[
        {'version': 1},
        {'reorder_thousandths': '0'},
        {'version': 0, 'reorder_thousandths': '0'},
        {'version': 1, 'reorder_thousandths': '9007199254740992'},
        {'version': 1, 'reorder_thousandths': '-1'},
        {'id': '../x'},
        {'unit': 'kg\n'},
        {'name_en': ''},
        {'name_sw': '\u202eChai'},
        {'barcode': 'a b'},
        {'barcode': 'x' * 129},
        {'unit': 'u' * 33},
        {'name_sw': 'y' * 121},
        {'creation_digest': 'sensitive'},
      ]) {
        expect(
          () => decode([
            {...row, ...extra},
          ]),
          invalid,
        );
      }
    },
  );

  test('reject mixed roles, duplicate rows and invalid page boundaries', () {
    expect(() => decode([row, row]), invalid);
    expect(
      () => decode([
        row,
        {...owner, 'id': '12345678-1234-4234-8234-123456789abd'},
      ]),
      invalid,
    );
    expect(() => decode([], next: 'next'), invalid);
    expect(() => decode([row], next: 'c', previous: 'c'), invalid);
    expect(() => decode([row], next: 'a' * 513), invalid);
    expect(() => decode([row], next: 'a b'), invalid);
    expect(() => ProductPage.decode([255], null), invalid);
    expect(
      () => ProductPage.decode(
        utf8.encode('{"products":[],"next":null,"cost":1}'),
        null,
      ),
      invalid,
    );
    expect(() => ProductPage.decode(List.filled(262145, 32), null), invalid);
  });
}
