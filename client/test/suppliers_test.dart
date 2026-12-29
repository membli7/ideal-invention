import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/purchases/suppliers.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '22345678-1234-4234-8234-123456789abc';
  const row = {'id': id, 'name': 'Maziwa & Chai'};
  final origin = Uri.https('shop.example.test');
  final denied = throwsA(isA<AuthFailure>());
  http.Response reply(Object body, [int status = 200]) => http.Response.bytes(
    utf8.encode(jsonEncode(body)),
    status,
    headers: {'content-type': 'application/json'},
  );
  test(
    'supplier pages preserve names, encode search, and pin the path',
    () async {
      final api = BrowserAuthApi(
        origin,
        MockClient((r) async {
          expect(r.url.path, '/shops/$shop/suppliers');
          expect(r.url.queryParameters, {'q': 'A&B + Maziwa', 'cursor': 'x:2'});
          expect(r.headers.containsKey('authorization'), isFalse);
          expect(r.followRedirects, isFalse);
          return reply({
            'suppliers': [row],
            'next': 'x:3',
          });
        }),
        () => '',
      );
      final page = await api.suppliers(
        const SupplierQuery(shop, term: 'A&B + Maziwa', cursor: 'x:2'),
      );
      expect(page.items.single.name, row['name']);
      expect(page.items.single.id, id);
      expect(page.next, 'x:3');
      expect(() => page.items.clear(), throwsUnsupportedError);
      api.close();
      await expectLater(api.suppliers(const SupplierQuery(shop)), denied);
    },
  );
  test('reject malformed projections, controls, duplicate rows and repeated cursors', () async {
    for (final data in [
      {
        'suppliers': [row, row],
        'next': null,
      },
      {
        'suppliers': [
          {...row, 'name': 'a\u202eb'},
        ],
        'next': null,
      },
      {
        'suppliers': [
          {...row, 'cost': '1'},
        ],
        'next': null,
      },
      {
        'suppliers': [
          {...row, 'id': 'invalid'},
        ],
        'next': null,
      },
      {
        'suppliers': [row],
        'next': 'repeat',
      },
      {'suppliers': [], 'next': 'more'},
      {
        'suppliers': [row],
        'next': null,
        'extra': 0,
      },
    ]) {
      await expectLater(
        const SupplierQuery(
          shop,
          cursor: 'repeat',
        ).read(MockClient((_) async => reply(data)), origin),
        denied,
      );
    }
    for (final value in ['', ' A', 'a\n', 'a' * 121]) {
      expect(() => SupplierWrite(shop, value), throwsFormatException);
      await expectLater(
        SupplierQuery(
          shop,
          term: value,
        ).read(MockClient((_) async => fail('sent invalid query')), origin),
        denied,
      );
    }
    expect(() => SupplierWrite('../wrong', 'Shop'), throwsFormatException);
  });
  test('both transports send immutable CSRF-protected creates and require matching IDs', () async {
    final tokens = AndroidTokens('a' * 43, 'b' * 43);
    final csrf = 'c' * 32;
    final change = SupplierWrite(shop, 'Chai');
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
        expect(r.url.path, '/shops/$shop/suppliers');
        expect(
          r.headers['authorization'],
          native ? 'Bearer ${tokens.access}' : null,
        );
        if (r.method == 'GET') return reply({'suppliers': [], 'next': null});
        expect(r.headers['x-csrftoken'], csrf);
        expect(jsonDecode(r.body), {'request_id': change.id, 'name': 'Chai'});
        return reply({'id': ++posts == 1 ? id : change.id}, 201);
      });
      final web = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
      final phone = AndroidAuthApi(origin, client);
      const query = SupplierQuery(shop);
      final page = native
          ? await phone.suppliers(tokens, query)
          : await web.suppliers(query);
      expect(page.items, isEmpty);
      var active = true;
      Future<void> send() => native
          ? phone.createSupplier(tokens, change, active: () => active)
          : web.createSupplier(change);
      await expectLater(send(), denied);
      await send();
      active = false;
      if (!native) web.close();
      await expectLater(send(), denied);
      expect(posts, 2);
    }
  });
}
