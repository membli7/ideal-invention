import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/login_challenge.dart';
import 'package:ideal_invention/features/purchases/stock_page.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const product = <String, Object?>{
    'id': '12345678-1234-4234-8234-123456789def',
    'name_en': 'Tea',
    'name_sw': 'Chai',
    'unit': 'kg',
    'sell_price_cents': '120',
    'quantity_thousandths': '1500',
    'negative': false,
  };
  const owner = {
    ...product,
    'sequence': '7',
    'reorder_thousandths': '1500',
    'value_cents': '9223372036854775807',
  };
  final origin = Uri.https('testserver');
  String payload(List<Object?> rows, [String? next]) =>
      jsonEncode({'stock': rows, 'next': next});
  http.Response ok(String data) =>
      http.Response(data, 200, headers: {'content-type': 'application/json'});
  Future<StockPage> read(
    List<Object?> rows, {
    bool privileged = true,
    String? next,
  }) => StockQuery(
    shop,
    owner: privileged,
    cursor: 'before',
  ).read(MockClient((_) async => ok(payload(rows, next))), origin);
  final denied = throwsA(isA<AuthFailure>());

  test(
    'owner filter, opaque cursor and full signed bigint stock value',
    () async {
      final client = MockClient((request) async {
        expect(request.url.path, '/shops/$shop/stock');
        expect(request.url.queryParameters, {'low': '1', 'cursor': 'after:1'});
        expect(request.headers['authorization'], 'Bearer sample');
        expect(request.followRedirects, isFalse);
        return ok(payload([owner], 'after:2'));
      });
      final page = await const StockQuery(
        shop,
        owner: true,
        low: true,
        cursor: 'after:1',
      ).read(client, origin, access: 'sample');
      expect(page.next, 'after:2');
      final item = page.stock.single;
      expect(item.valueCents, BigInt.parse('9223372036854775807'));
      expect(item.sequence, '7');
      expect(item.reorderThousandths, 1500);
      expect(item.quantityThousandths, 1500);
      expect(item.nameSw, 'Chai');
      expect(() => page.stock.clear(), throwsUnsupportedError);
    },
  );
  test('negative, unpriced and zero-value stock stay distinct', () async {
    final negative = {
      ...product,
      'quantity_thousandths': '-9007199254740991',
      'negative': true,
    };
    final row = (await read([negative], privileged: false)).stock.single;
    expect(row.quantityThousandths, -9007199254740991);
    expect(row.valueCents, isNull);
    expect(row.reorderThousandths, isNull);
    expect(
      (await read([
        {...owner, 'value_cents': null},
      ])).stock.single.valueCents,
      isNull,
    );
    expect(
      (await read([
        {...owner, 'value_cents': '0'},
      ])).stock.single.valueCents,
      BigInt.zero,
    );
    expect(
      (await read([
        {
          ...owner,
          'sequence': '0',
          'quantity_thousandths': '0',
          'value_cents': '0',
        },
      ])).stock.single.sequence,
      '0',
    );
  });
  test('wrong role, duplicate identity, unsafe text and inconsistent numbers fail closed', () async {
    await expectLater(read([owner], privileged: false), denied);
    await expectLater(read([product]), denied);
    await expectLater(read([owner, owner]), denied);
    await expectLater(read([owner], next: 'before'), denied);
    await expectLater(read([], next: 'new'), denied);
    for (final fields in <Map<String, Object?>>[
      {'other': null},
      {'name_sw': '\n'},
      {'unit': ' kg'},
      {'id': 'bad'},
      {'value_cents': '9223372036854775808'},
      {'value_cents': 1},
      {'sequence': '01'},
      {'sequence': '0'},
      {'negative': true},
      {'quantity_thousandths': '0'},
      {'quantity_thousandths': '-1', 'negative': true},
      {'quantity_thousandths': '-0'},
      {'quantity_thousandths': '9007199254740992'},
      {'reorder_thousandths': '-1'},
      {'sell_price_cents': '0'},
    ]) {
      await expectLater(
        read([
          {...owner, ...fields},
        ]),
        denied,
        reason: fields.toString(),
      );
    }
  });
  test(
    'wrong path and attendant low-stock requests never send credentials',
    () async {
      final client = MockClient((_) async => fail('unexpected request'));
      await expectLater(
        const StockQuery('../x', owner: true).read(client, origin),
        denied,
      );
      await expectLater(
        const StockQuery(shop, owner: false, low: true).read(client, origin),
        denied,
      );
    },
  );
  test('low pages enforce the threshold and response size bound', () async {
    final client = MockClient(
      (_) async => ok(
        payload([
          {...owner, 'quantity_thousandths': '1501'},
        ]),
      ),
    );
    await expectLater(
      const StockQuery(shop, owner: true, low: true).read(client, origin),
      denied,
    );
    final rows = List.generate(
      51,
      (i) => {
        ...owner,
        'id': "12345678-1234-4234-8234-${i.toString().padLeft(12, '0')}",
      },
    );
    expect((await read(rows.take(50).toList())).stock.length, 50);
    await expectLater(read(rows), denied);
    final large = MockClient((_) async => ok(' ' * 262144 + payload([])));
    await expectLater(
      const StockQuery(shop, owner: true).read(large, origin),
      denied,
    );
  });
}
