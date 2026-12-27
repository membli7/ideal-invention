import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';
import 'package:ideal_invention/features/catalog/product_query.dart';
import 'package:ideal_invention/features/shell/shop_page.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  final origin = Uri.parse('https://shop.example.test:8443');
  final tokens = AndroidTokens('a' * 43, 'b' * 43);
  final invalid = throwsA(isA<AuthFailure>());
  http.Response ok() => http.Response(
    jsonEncode({'products': [], 'next': null}),
    200,
    headers: {'content-type': 'application/json'},
  );
  for (final native in [false, true]) {
    group(native ? 'Android' : 'Browser', () {
      late Future<ProductPage> Function(ProductQuery) read;
      late Future<http.Response> Function() respond;
      late void Function() close;
      final sent = <http.Request>[];
      setUp(() {
        sent.clear();
        respond = () async => ok();
        final client = MockClient((r) async {
          sent.add(r);
          return respond();
        });
        if (native) {
          final api = AndroidAuthApi(origin, client);
          close = api.close;
          read = (query) => api.products(tokens, query);
        } else {
          final api = BrowserAuthApi(
            origin,
            client,
            () => fail('session cookie read'),
          );
          close = api.close;
          read = api.products;
        }
        addTearDown(close);
      });
      test('scope, parameters and credentials stay separate', () async {
        final page = await read(
          const ProductQuery(
            shop,
            term: 'A & B',
            cursor: 'c:/?x',
            archived: true,
          ),
        );
        expect(page.products, isEmpty);
        expect(sent.single.url.queryParameters, {
          'q': 'A & B',
          'cursor': 'c:/?x',
          'archived': '1',
        });
        await read(const ProductQuery(shop, barcode: '00+/?#'));
        expect(sent.last.url.queryParameters, {'barcode': '00+/?#'});
        for (final r in sent) {
          expect(r.url.origin, origin.origin);
          expect(r.url.path, '/shops/$shop/products');
          expect(r.method, 'GET');
          expect(r.followRedirects, isFalse);
          expect(
            r.headers['authorization'],
            native ? 'Bearer ${tokens.access}' : null,
          );
          expect(r.headers['cookie'], isNull);
          expect(r.bodyBytes, isEmpty);
        }
      });
      test('reject malformed inputs locally', () async {
        for (final q in [
          const ProductQuery('../auth'),
          const ProductQuery(shop, barcode: 'a b'),
          const ProductQuery(shop, term: ' '),
          const ProductQuery(shop, term: 'a', barcode: 'b'),
          const ProductQuery(shop, term: 'a\nb'),
          ProductQuery(shop, cursor: 'a' * 513),
        ]) {
          await expectLater(read(q), invalid);
        }
        expect(sent, isEmpty);
      });
      test(
        'redirects, invalid data, oversized replies and closed sessions fail',
        () async {
          for (final r in [
            http.Response('', 302),
            http.Response('', 401),
            http.Response('{}', 200),
            http.Response(
              '{}',
              200,
              headers: {'content-type': 'application/json'},
            ),
            http.Response(
              ' ' * 262145,
              200,
              headers: {'content-type': 'application/json'},
            ),
          ]) {
            respond = () async => r;
            await expectLater(read(const ProductQuery(shop)), invalid);
          }
          respond = () async => throw http.ClientException('offline');
          await expectLater(
            read(const ProductQuery(shop)),
            throwsA(isA<ShopOffline>()),
          );
          final started = Completer<void>();
          final pending = Completer<http.Response>();
          respond = () {
            started.complete();
            return pending.future;
          };
          final result = read(const ProductQuery(shop));
          await started.future;
          close();
          pending.complete(ok());
          await expectLater(result, invalid);
        },
      );
    });
  }
}
