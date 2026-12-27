import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';
import 'package:ideal_invention/features/catalog/product_write.dart';

import 'support/products.dart';

void main() {
  const shop = '32345678-1234-4234-8234-123456789abc';
  final origin = Uri.parse('https://shop.example.test:8443');
  final tokens = AndroidTokens('a' * 43, 'b' * 43);
  final item = ProductPage.decode(
    productList(owner: true).bodyBytes,
    null,
  ).products.single;
  ProductWrite save({
    String shopId = shop,
    String price = '45.90',
    String level = '1.2',
    ProductSummary? previous,
    String code = '00123',
    String name = 'Milk',
  }) => ProductWrite.save(
    shopId,
    nameEn: name,
    nameSw: 'Maziwa',
    unit: 'L',
    barcode: code,
    price: price,
    reorder: level,
    previous: previous,
  );
  test('canonical digits, exact web bounds and immutable retry payload', () {
    final write = save();
    expect(write.data, {
      'request_id': write.id,
      'name_en': 'Milk',
      'name_sw': 'Maziwa',
      'unit': 'L',
      'barcode': '00123',
      'sell_price_cents': '4590',
      'reorder_thousandths': '1200',
    });
    expect(
      write.id,
      matches(
        RegExp(
          r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
        ),
      ),
    );
    expect(() => write.data.clear(), throwsUnsupportedError);
    expect(save().id, isNot(write.id));
    final max = save(price: '90071992547409.91', level: '9007199254740.991');
    for (final key in ['sell_price_cents', 'reorder_thousandths']) {
      expect(max.data[key], '9007199254740991');
    }
    expect(save(price: '0.01').data['sell_price_cents'], '1');
    expect(save(level: '0').data['reorder_thousandths'], '0');
    expect(save(price: '6').data['sell_price_cents'], '600');
  });
  test('reject ambiguous values and invalid targets before networking', () {
    const invalid = throwsFormatException;
    for (final v in [
      '',
      '0',
      '00',
      '-1',
      '1.002',
      '1e2',
      '2 ',
      'NaN',
      '1.',
      '1,2',
      '90071992547409.92',
      '1' * 100,
    ]) {
      expect(() => save(price: v), invalid, reason: v);
    }
    for (final v in ['', '-1', '1.0021', '1e2', '2 ', '9007199254740.992']) {
      expect(() => save(level: v), invalid);
    }
    for (final v in ['', ' Milk', 'X\nY', 'x' * 121, '\u202eX']) {
      expect(() => save(name: v), invalid);
    }
    expect(() => save(shopId: '../auth'), invalid);
    expect(() => save(code: 'a b'), invalid);
    final staff = ProductPage.decode(
      productList().bodyBytes,
      null,
    ).products.single;
    expect(() => save(previous: staff), invalid);
    expect(() => ProductWrite.archive(shop, staff), invalid);
  });

  for (final native in [false, true]) {
    group(native ? 'Android' : 'Browser', () {
      late Future<void> Function(ProductWrite) send;
      late Future<http.Response> Function(http.Request) respond;
      late void Function() close;
      final posts = <http.Request>[];
      final csrf = 'z' * 32;
      final invalid = throwsA(isA<AuthFailure>());
      http.Response ok(String id, int version) => http.Response(
        jsonEncode({'id': id, 'version': version}),
        version == 1 ? 201 : 200,
        headers: {'content-type': 'application/json'},
      );
      setUp(() {
        posts.clear();
        final client = MockClient((r) async {
          expect(r.followRedirects, isFalse);
          expect(r.url.origin, origin.origin);
          if (r.method == 'GET') {
            expect(r.url.path, '/auth/csrf');
            expect(r.headers['authorization'], isNull);
            return http.Response(
              '',
              204,
              headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
            );
          }
          expect(r.method, 'POST');
          expect(
            r.headers['authorization'],
            native ? 'Bearer ${tokens.access}' : null,
          );
          expect(r.headers['cookie'], native ? 'csrftoken=$csrf' : null);
          expect(r.headers['x-csrftoken'], csrf);
          expect(r.headers['content-type'], 'application/json');
          posts.add(r);
          return respond(r);
        });
        if (native) {
          final api = AndroidAuthApi(origin, client);
          close = api.close;
          send = (write) => api.writeProduct(tokens, write, active: () => true);
        } else {
          final api = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
          close = api.close;
          send = api.writeProduct;
        }
        addTearDown(close);
      });
      test(
        'create, edit and archive confirm matching server versions',
        () async {
          final a = save(name: 'Maziwa 🥛');
          final b = save(previous: item);
          final c = ProductWrite.archive(shop, item);
          respond = (_) async => ok(a.id, 1);
          await send(a);
          respond = (_) async => ok(item.id, 2);
          await send(b);
          await send(c);
          const base = '/shops/$shop/products';
          expect(posts.map((r) => r.url.path), [
            base,
            '$base/${item.id}/edit',
            '$base/${item.id}/archive',
          ]);
          expect(jsonDecode(utf8.decode(posts.first.bodyBytes)), a.data);
          expect(b.data['version'], '1');
          expect(jsonDecode(posts[1].body), b.data);
          expect(jsonDecode(posts[2].body), {
            'request_id': c.data['request_id'],
            'version': '1',
          });
          expect(c.data['request_id'], isNot(b.data['request_id']));
        },
      );
      test('no automatic retry, reject mismatches, preserve conflict and request ID', () async {
        final a = save();
        for (final reply in [
          ok(item.id, 1),
          http.Response(
            '{"id":"${a.id}","version":2}',
            201,
            headers: {'content-type': 'application/json'},
          ),
          http.Response('{}', 201),
          http.Response(
            ' ' * 1025,
            201,
            headers: {'content-type': 'application/json'},
          ),
          http.Response('', 302),
        ]) {
          respond = (_) async => reply;
          await expectLater(send(a), invalid);
        }
        respond = (_) async => http.Response('', 409);
        await expectLater(
          send(a),
          throwsA(isA<AuthFailure>().having((e) => e.status, 'status', 409)),
        );
        expect(posts, hasLength(6));
        expect(posts.map((r) => r.body).toSet(), hasLength(1));
      });
      test('closing in flight cannot return success', () async {
        final write = save();
        final started = Completer<void>();
        final result = Completer<http.Response>();
        respond = (_) {
          started.complete();
          return result.future;
        };
        final pending = send(write);
        await started.future;
        close();
        result.complete(ok(write.id, 1));
        await expectLater(pending, invalid);
      });
    });
  }
}
