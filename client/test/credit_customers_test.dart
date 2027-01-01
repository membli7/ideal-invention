import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/sales/credit_customers.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '22345678-1234-4234-8234-123456789abc';
  const label = 'Mteja & Chai ☕';
  const row = {'id': id, 'label': label};
  final origin = Uri.https('shop.example.test');
  final denied = throwsA(isA<AuthFailure>());
  http.Response reply(Object body, [int status = 200]) => http.Response.bytes(
    utf8.encode(jsonEncode(body)),
    status,
    headers: {'content-type': 'application/json'},
  );

  test(
    'keep duplicate labels distinct by ID and preserve shop scope',
    () async {
      const query = CustomerQuery(shop, cursor: 'x:1');
      final result = await query.read(
        MockClient((r) async {
          expect(r.url.path, '/shops/$shop/customers');
          expect(r.url.queryParameters, {'cursor': 'x:1'});
          expect(r.followRedirects, isFalse);
          return reply({
            'customers': [
              row,
              {...row, 'id': shop},
            ],
            'next': 'x:2',
          });
        }),
        origin,
      );
      expect(result.next, 'x:2');
      expect(result.items.map((c) => c.id), [id, shop]);
      expect(result.items.map((c) => c.label), [label, label]);
      expect(result.items.every((c) => c.shopId == shop), isTrue);
      expect(() => result.items.clear(), throwsUnsupportedError);
    },
  );

  test(
    'reject unsafe input, extra fields, invalid IDs and bad pages',
    () async {
      for (final value in [
        '',
        ' A',
        'a\n',
        'x\u202ey',
        'x\u200by',
        'x' * 121,
      ]) {
        expect(() => CustomerWrite(shop, value), throwsFormatException);
      }
      expect(() => CustomerWrite('../shop', label), throwsFormatException);
      for (final query in [
        const CustomerQuery('../shop'),
        const CustomerQuery(shop, cursor: 'bad cursor'),
      ]) {
        await expectLater(
          query.read(
            MockClient((_) async => fail('sent invalid query')),
            origin,
          ),
          denied,
        );
      }
      for (final rows in [
        [row, row],
        [
          {...row, 'phone': 'extra'},
        ],
        [
          {...row, 'id': id.replaceAll('-4', '-1')},
        ],
        [
          {...row, 'label': 'a\u202eb'},
        ],
        [null],
        List.generate(
          51,
          (n) => {
            ...row,
            'id': id.replaceRange(0, 2, n.toString().padLeft(2, '0')),
          },
        ),
      ]) {
        await expectLater(
          const CustomerQuery(shop).read(
            MockClient((_) async => reply({'customers': rows, 'next': null})),
            origin,
          ),
          denied,
        );
      }
      for (final bad in [
        {
          'customers': [row],
          'next': 'repeat',
        },
        {
          'customers': [row],
          'next': 'bad cursor',
        },
        {'customers': [], 'next': 'abc'},
        {'customers': [], 'next': null, 'extra': true},
      ]) {
        await expectLater(
          const CustomerQuery(
            shop,
            cursor: 'repeat',
          ).read(MockClient((_) async => reply(bad)), origin),
          denied,
        );
      }
    },
  );

  test('both transports send immutable CSRF-protected creates and require matching IDs', () async {
    final tokens = AndroidTokens('a' * 43, 'b' * 43);
    final csrf = 'c' * 32;
    final change = CustomerWrite(shop, label);
    expect(() => change.data.clear(), throwsUnsupportedError);
    for (final native in [true, false]) {
      int posts = 0;
      final client = MockClient((r) async {
        if (r.url.path == '/auth/csrf')
          return http.Response(
            '',
            204,
            headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
          );
        expect(r.url.path, '/shops/$shop/customers');
        expect(
          r.headers['authorization'],
          native ? 'Bearer ${tokens.access}' : null,
        );
        if (r.method == 'GET') return reply({'customers': [], 'next': null});
        expect(r.headers['x-csrftoken'], csrf);
        expect(jsonDecode(r.body), {'request_id': change.id, 'label': label});
        return reply({'id': ++posts == 1 ? id : change.id}, 201);
      });
      final web = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
      final phone = AndroidAuthApi(origin, client);
      const query = CustomerQuery(shop);
      final page = native
          ? await phone.customers(tokens, query)
          : await web.customers(query);
      expect(page.items, isEmpty);
      var active = true;
      Future<void> send() => native
          ? phone.createCustomer(tokens, change, active: () => active)
          : web.createCustomer(change);
      await expectLater(send(), denied);
      await send();
      active = false;
      if (!native) web.close();
      await expectLater(send(), denied);
      expect(posts, 2);
    }
  });
}
