import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/purchases/order.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const order = '22345678-1234-4234-8234-123456789abc';
  const product = '32345678-1234-4234-8234-123456789abc';
  const receipt = '42345678-1234-4234-8234-123456789abc';
  const line = {
    'product_id': product,
    'unit': 'kg',
    'quantity_thousandths': '250',
    'name_en': 'Tea',
    'name_sw': 'Chai',
    'cost_cents': '9007199254740991',
  };
  const row = {
    'id': order,
    'supplier': null,
    'created_at': '2026-12-29T21:10:00.123456Z',
    'total_cents': '9007199254740991',
    'lines': [line],
    'assignment_id': null,
    'receipt_id': null,
    'reversed': false,
  };
  const query = HistoryQuery(shop, cursor: 'more:1');
  final origin = Uri.https('shop.example.test');
  http.Response json(Object data) => http.Response.bytes(
    utf8.encode(jsonEncode(data)),
    200,
    headers: {'content-type': 'application/json'},
  );
  Future<HistoryPage> read(List<Object> rows, {String? next}) => query.read(
    MockClient((r) async => json({'purchases': rows, 'next': next})),
    origin,
  );
  test('owner history uses authenticated reads and resumes without creating another order', () async {
    final tokens = AndroidTokens('a' * 43, 'b' * 43);
    for (final native in [true, false]) {
      final client = MockClient((r) async {
        expect(
          r.headers['authorization'],
          native ? 'Bearer ${tokens.access}' : null,
        );
        expect(r.method, 'GET');
        expect(r.followRedirects, isFalse);
        expect(r.url.path, '/shops/$shop/purchase-history');
        expect(r.url.queryParameters, {'cursor': 'more:1'});
        return json({
          'purchases': [row],
          'next': 'more:2',
        });
      });
      final page = native
          ? await AndroidAuthApi(origin, client).history(tokens, query)
          : await BrowserAuthApi(origin, client, () => '').history(query);
      expect(page.next, 'more:2');
      final saved = page.orders.single;
      expect(saved.id, order);
      expect(saved.lines.single.nameSw, 'Chai');
      expect(saved.createdAt.isUtc, isTrue);
      expect(saved.latest.receipt().data['purchase_id'], order);
      expect(() => saved.latest.reversal(), throwsStateError);
      expect(() => saved.lines.clear(), throwsUnsupportedError);
    }
  });
  test(
    'whole line cents remain exact and only active receipts can be reversed',
    () async {
      final page = await read([
        {
          ...row,
          'receipt_id': receipt,
          'assignment_id': shop,
          'supplier': 'Tea farm',
          'lines': [
            line,
            {...line, 'product_id': shop},
          ],
          'total_cents': '18014398509481982',
        },
      ]);
      final saved = page.orders.single;
      expect(saved.latest.totalCents.toString(), '18014398509481982');
      expect(saved.latest.reversal().data['receipt_id'], receipt);
      expect(() => saved.latest.receipt(), throwsStateError);
      final reversed = (await read([
        {...row, 'receipt_id': receipt, 'reversed': true},
      ])).orders.single;
      expect(() => reversed.latest.receipt(), throwsStateError);
      expect(() => reversed.latest.reversal(), throwsStateError);
    },
  );
  test('reject inconsistent lifecycle, corrupt totals, duplicate and malformed pages', () async {
    for (final change in [
      {'supplier': ' '},
      {'created_at': '2026-02-30T11:11:11Z'},
      {'receipt_id': 'oops'},
      {'reversed': true},
      {'total_cents': '0'},
      {'extra': true},
      {'lines': []},
      {
        'lines': [line, line],
        'total_cents': '18014398509481982',
      },
      for (final field in [
        {'unit': ' '},
        {'quantity_thousandths': '0'},
        {'quantity_thousandths': '9007199254740992'},
        {'name_sw': 'x\n'},
        {'cost_cents': 1},
      ])
        {
          'lines': [
            {...line, ...field},
          ],
        },
    ]) {
      await expectLater(
        read([
          {...row, ...change},
        ]),
        throwsA(isA<AuthFailure>()),
      );
    }
    await expectLater(read([row, row]), throwsA(isA<AuthFailure>()));
    await expectLater(read([row], next: 'more:1'), throwsA(isA<AuthFailure>()));
  });
}
