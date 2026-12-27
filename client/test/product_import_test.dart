import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/product_import.dart';

void main() {
  const valid = {
    'name_en': 'Milk',
    'name_sw': 'Maziwa',
    'unit': 'L',
    'barcode': '00123',
    'sell_price_cents': '9007199254740991',
    'reorder_thousandths': '50',
  };
  const first = {'line': 2, 'fields': valid};
  const csv =
      'name_en,name_sw,unit,barcode,sell_price_kes,reorder_level\r\nMilk,Maziwa,L,00123,90071992547409.91,0.050\r\n';
  List<int> encode(Object? payload) => utf8.encode(jsonEncode(payload));
  ProductPreview decode(List<Object?> rows) =>
      ProductPreview.decode(utf8.encode(csv), encode({'rows': rows}));
  test(
    'confirmation preserves a leading UTF-8 BOM and original CRLF bytes',
    () {
      final file = [0xef, 0xbb, 0xbf, ...utf8.encode(csv)];
      final preview = ProductPreview.decode(
        file,
        encode({
          'rows': [first],
        }),
      );
      expect(utf8.encode(preview.confirmBody()['csv'] as String), file);
    },
  );

  test('stable client UUIDs and exact file survive confirmation retry', () {
    final preview = decode([first]);
    expect(preview.rows.single.fields, valid);
    expect(preview.rows.single.line, 2);
    expect(preview.rows.single.error, isNull);
    expect(preview.canConfirm, isTrue);
    final body = preview.confirmBody();
    expect(body['csv'], csv);
    final ids = body['request_ids'] as List<String>;
    expect(
      ids.single,
      matches(
        RegExp(
          r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
        ),
      ),
    );
    expect(preview.confirmBody(), body);
    expect(() => ids.clear(), throwsUnsupportedError);
    preview.verify(encode({'ids': ids}));
    for (final wrong in [
      [],
      ['unknown'],
      [...ids, ...ids],
    ]) {
      expect(
        () => preview.verify(encode({'ids': wrong})),
        throwsFormatException,
      );
    }
  });
  test('all row issues block the full file', () {
    for (final code in [
      'invalid_product',
      'columns',
      'duplicate_barcode',
      'barcode_taken',
      'sell_price_kes',
      'reorder_level',
    ]) {
      final preview = decode([
        first,
        {'line': 3, 'error': code},
      ]);
      expect(preview.canConfirm, isFalse);
      expect(preview.rows.last.error?.name, code);
      expect(() => preview.confirmBody(), throwsStateError);
    }
  });
  test('reject malformed pages, unordered rows, impossible data and uploads over the cap', () {
    for (final rows in [
      [],
      [first, first],
      [
        first,
        {'line': 1, 'error': 'columns'},
      ],
      [
        {'line': 2, 'error': 'untrusted'},
      ],
      [
        {...first, 'error': 'columns'},
      ],
      [
        {
          'line': 2,
          'fields': {...valid, 'cost': '0'},
        },
      ],
      [
        {
          'line': 2,
          'fields': {...valid, 'barcode': 'a b'},
        },
      ],
      [
        {
          'line': 2,
          'fields': {...valid, 'sell_price_cents': '0'},
        },
      ],
      [
        {
          'line': 2,
          'fields': {...valid, 'reorder_thousandths': '9007199254740992'},
        },
      ],
      List.generate(201, (i) => {'line': i + 2, 'error': 'columns'}),
    ]) {
      expect(() => decode(rows), throwsFormatException);
    }
    for (final input in <List<int>>[
      [],
      [255],
      List.filled(131073, 65),
    ]) {
      expect(
        () => ProductPreview.decode(
          input,
          encode({
            'rows': [first],
          }),
        ),
        throwsFormatException,
      );
    }
    expect(
      () => ProductPreview.decode(utf8.encode(csv), List.filled(524289, 32)),
      throwsFormatException,
    );
  });
}
