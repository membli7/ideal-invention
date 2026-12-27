import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/shell/shop_page.dart';

void main() {
  const row = {'id': '12345678-1234-4234-8234-123456789abc', 'name': 'Duka'};
  const page = {
    'shops': [row],
    'next': 'opaque:cursor',
  };
  final origin = Uri.parse('https://shop.example.test:8443');
  final tokens = AndroidTokens('a' * 43, 'b' * 43);
  http.Response reply(Object value) => http.Response.bytes(
    utf8.encode(jsonEncode(value)),
    200,
    headers: {'content-type': 'application/json'},
  );
  final invalid = throwsA(isA<AuthFailure>());

  for (final android in [false, true]) {
    late Future<ShopPage> Function(String?) load;
    late Future<http.Response> Function() respond;
    final sent = <http.Request>[];
    setUp(() {
      sent.clear();
      respond = () async => reply(page);
      final client = MockClient((r) async {
        sent.add(r);
        return respond();
      });
      if (android) {
        final api = AndroidAuthApi(origin, client);
        addTearDown(api.close);
        load = (cursor) => api.shops(tokens, cursor);
      } else {
        final api = BrowserAuthApi(origin, client, () => fail('read cookies'));
        addTearDown(api.close);
        load = api.shops;
      }
    });
    test(
      'uses only the appropriate session and opaque cursor android=$android',
      () async {
        final first = await load(null);
        expect(first.names, ['Duka']);
        expect(first.next, 'opaque:cursor');
        respond = () async => reply({'shops': [], 'next': null});
        final last = await load(first.next);
        expect(last.names, isEmpty);
        expect(last.next, isNull);
        expect(sent.first.url, origin.resolve('/shops'));
        expect(sent.last.url.queryParameters, {'cursor': first.next});
        for (final r in sent) {
          expect(r.url.origin, origin.origin);
          expect(r.url.path, '/shops');
          expect(r.method, 'GET');
          expect(r.bodyBytes, isEmpty);
          expect(r.followRedirects, isFalse);
          expect(r.headers['cookie'], isNull);
          expect(
            r.headers['authorization'],
            android ? 'Bearer ${tokens.access}' : null,
          );
        }
      },
    );
    test(
      'deny invalid pages and signed-out sessions android=$android',
      () async {
        for (final body in [
          {},
          {'shops': []},
          {...page, 'cost': 1},
          {...page, 'next': 42},
          {...page, 'next': ''},
          {
            ...page,
            'shops': [row, row],
          },
          {
            ...page,
            'shops': [
              {...row, 'phone': 'private'},
            ],
          },
          {
            ...page,
            'shops': [
              {...row, 'id': 'x'},
            ],
          },
          {
            ...page,
            'shops': [
              {...row, 'name': 'bad\ntext'},
            ],
          },
          {
            ...page,
            'shops': [
              {...row, 'name': 'x' * 121},
            ],
          },
          {...page, 'shops': List.filled(51, row)},
        ]) {
          respond = () async => reply(body);
          await expectLater(load(null), invalid);
        }
        respond = () async => reply(page);
        await expectLater(load('opaque:cursor'), invalid);
        for (final r in [
          http.Response('private', 401),
          http.Response('', 302),
          http.Response(jsonEncode(page), 200),
          http.Response(
            ' ' * 131073,
            200,
            headers: {'content-type': 'application/json'},
          ),
        ]) {
          respond = () async => r;
          await expectLater(load(null), invalid);
        }
      },
    );
    test(
      'connection failure is distinct from invalid data android=$android',
      () async {
        respond = () async => throw http.ClientException('private');
        await expectLater(load(null), throwsA(isA<ShopOffline>()));
      },
    );
    testWidgets('bounded wait for a stalled response android=$android', (
      t,
    ) async {
      respond = () => Completer<http.Response>().future;
      final result = expectLater(load(null), throwsA(isA<ShopOffline>()));
      await t.pump(const Duration(seconds: 16));
      await result;
    });
  }
}
