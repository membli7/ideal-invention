import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/purchases/deliveries.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const assignment = '22345678-1234-4234-8234-123456789abc';
  const product = '32345678-1234-4234-8234-123456789abc';
  const line = {
    'product_id': product,
    'unit': 'kg',
    'quantity_thousandths': '250',
  };
  const row = {
    'id': assignment,
    'confirmed_by_me': false,
    'items': [line],
  };
  const query = DeliveryQuery(shop, cursor: 'more:1');
  final origin = Uri.https('shop.example.test');
  http.Response json(Object data, [int status = 200]) => http.Response.bytes(
    utf8.encode(jsonEncode(data)),
    status,
    headers: {'content-type': 'application/json'},
  );
  Future<DeliveryPage> read(List<Object> rows, {String? next}) => query.read(
    MockClient((r) async => json({'deliveries': rows, 'next': next})),
    origin,
  );
  test(
    'assigned quantities cannot be changed or received twice from history',
    () async {
      final page = await read([row], next: 'more:2');
      expect(page.next, 'more:2');
      final delivery = page.deliveries.single;
      expect(delivery.id, assignment);
      expect(delivery.items.single.unit, 'kg');
      expect(delivery.items.single.thousandths, 250);
      expect(() => delivery.items.clear(), throwsUnsupportedError);
      expect(() => delivery.confirm({}), throwsFormatException);
      expect(() => delivery.confirm({product: 251}), throwsFormatException);
      expect(
        () => delivery.confirm({product: 250, shop: 10}),
        throwsFormatException,
      );
      final done = (await read([
        {...row, 'confirmed_by_me': true},
      ])).deliveries.single;
      expect(() => done.confirm({product: 250}), throwsStateError);
    },
  );
  test('reject unexpected prices and ambiguous delivery pages', () async {
    for (final rows in [
      [row, row],
      List.filled(11, row),
      [
        {...row, 'purchase_id': shop},
      ],
      [
        {...row, 'confirmed_by_me': 1},
      ],
      [
        {...row, 'id': 'x'},
      ],
      for (final lines in [
        [],
        [line, line],
        List.filled(101, line),
        [
          {...line, 'unit': 'kg\n'},
        ],
        [
          {...line, 'cost_cents': '1'},
        ],
        for (final q in [1, '0', '01', '1.2', '9007199254740992'])
          [
            {...line, 'quantity_thousandths': q},
          ],
      ])
        [
          {...row, 'items': lines},
        ],
    ]) {
      await expectLater(read(rows), throwsA(isA<AuthFailure>()));
    }
    await expectLater(read([row], next: 'more:1'), throwsA(isA<AuthFailure>()));
    await expectLater(read([], next: 'more:2'), throwsA(isA<AuthFailure>()));
  });
  test(
    'both sessions send only assigned quantities and replay one receipt key',
    () async {
      final tokens = AndroidTokens('a' * 43, 'b' * 43);
      final csrf = 'c' * 32;
      for (final native in [true, false]) {
        final bodies = <String>[];
        final client = MockClient((r) async {
          if (r.url.path == '/auth/csrf')
            return http.Response(
              '',
              204,
              headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
            );
          expect(
            r.headers['authorization'],
            native ? 'Bearer ${tokens.access}' : null,
          );
          expect(r.followRedirects, isFalse);
          if (r.method == 'GET') {
            expect(r.url.path, '/shops/$shop/deliveries');
            expect(r.url.queryParameters, {'cursor': 'more:1'});
            return json({
              'deliveries': [row],
              'next': null,
            });
          }
          expect(r.headers['x-csrftoken'], csrf);
          expect(r.url.path, '/shops/$shop/receipts-of-stock');
          bodies.add(r.body);
          return json({
            'id': bodies.length == 1 ? shop : jsonDecode(r.body)['request_id'],
          }, 201);
        });
        final android = AndroidAuthApi(origin, client);
        final browser = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
        final page = native
            ? await android.deliveries(tokens, query)
            : await browser.deliveries(query);
        final receipt = page.deliveries.single.confirm({product: 250});
        Future<void> send() => native
            ? android.receive(tokens, receipt, active: () => true)
            : browser.receive(receipt);
        await expectLater(send(), throwsA(isA<AuthFailure>()));
        await send();
        expect(bodies, hasLength(2));
        expect(bodies.last, bodies.first);
        expect(jsonDecode(bodies.first), {
          'assignment_id': assignment,
          'request_id': receipt.id,
          'quantities': {product: '250'},
        });
      }
    },
  );
}
