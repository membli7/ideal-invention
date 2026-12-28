import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/catalog/catalog_imports.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const base = '/shops/$shop/products/import';
  const csv =
      '\ufeffname_en,name_sw,unit,barcode,sell_price_kes,reorder_level\r\nMilk,Maziwa,L,001,20.50,1.5\r\n';
  const row = {
    'line': 2,
    'fields': {
      'name_en': 'Milk',
      'name_sw': 'Maziwa',
      'unit': 'L',
      'barcode': '001',
      'sell_price_cents': '2050',
      'reorder_thousandths': '1500',
    },
  };
  const json = {'content-type': 'application/json; charset=utf-8'};
  final failClosed = throwsA(isA<AuthFailure>());
  final origin = Uri.parse('https://shop.example.test:8443');
  for (final native in [false, true]) {
    group(native ? 'Android' : 'Browser', () {
      late CatalogImports api;
      late void Function() close;
      late Future<http.Response> Function(http.Request) reply;
      final posts = <http.Request>[];
      final tokens = AndroidTokens('a' * 43, 'b' * 43);
      final csrf = 'z' * 32;
      int bootstraps = 0;
      bool active = true;
      http.Response ok() => http.Response(
        jsonEncode({
          'rows': [row],
        }),
        200,
        headers: json,
      );
      setUp(() {
        posts.clear();
        bootstraps = 0;
        active = true;
        reply = (_) async => ok();
        final client = MockClient((r) async {
          expect(r.url.origin, origin.origin);
          expect(r.followRedirects, isFalse);
          if (r.method == 'GET') {
            expect(r.url.path, '/auth/csrf');
            expect(r.headers['authorization'], isNull);
            bootstraps++;
            return http.Response(
              '',
              204,
              headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
            );
          }
          posts.add(r);
          expect(r.method, 'POST');
          expect(
            r.headers['authorization'],
            native ? 'Bearer ${tokens.access}' : null,
          );
          expect(r.headers['cookie'], native ? 'csrftoken=$csrf' : null);
          expect(r.headers['x-csrftoken'], csrf);
          return reply(r);
        });
        if (native) {
          final android = AndroidAuthApi(origin, client);
          api = CatalogImports(
            (upload) => android.upload(tokens, upload, active: () => active),
          );
          close = android.close;
        } else {
          final browser = BrowserAuthApi(
            origin,
            client,
            () => 'csrftoken=$csrf',
          );
          api = browser.imports;
          close = browser.close;
        }
        addTearDown(close);
      });
      test(
        'preview copies reviewed bytes and retry keeps shop and keys',
        () async {
          final input = utf8.encode(csv);
          final pending = api.preview(shop, input);
          input[0] = 65;
          final review = await pending;
          expect(review.preview.canConfirm, isTrue);
          expect(posts.single.bodyBytes, utf8.encode(csv));
          expect(
            posts.single.headers['content-type'],
            'text/csv; charset=utf-8',
          );
          expect(posts.single.url.path, '$base/preview');
          reply = (_) async => throw http.ClientException('private');
          await expectLater(review.confirm(), failClosed);
          expect(posts, hasLength(2));
          reply = (r) async => http.Response(
            jsonEncode({'ids': jsonDecode(r.body)['request_ids']}),
            201,
            headers: json,
          );
          await review.confirm();
          expect(posts[1].bodyBytes, posts[2].bodyBytes);
          expect(jsonDecode(utf8.decode(posts.last.bodyBytes))['csv'], csv);
          expect(posts.last.url.path, '$base/confirm');
          expect(posts.last.headers['content-type'], 'application/json');
          expect(bootstraps, 3);
        },
      );
      test('invalid files and paths never start CSRF', () async {
        for (final input in [
          <int>[],
          [255],
          [0],
          List.filled(131073, 65),
        ]) {
          await expectLater(api.preview(shop, input), failClosed);
        }
        await expectLater(api.preview('../auth', utf8.encode(csv)), failClosed);
        expect(bootstraps, 0);
      });
      test('errors prevent confirmation and responses are bounded', () async {
        reply = (_) async => http.Response(
          jsonEncode({
            'rows': [
              {'line': 2, 'error': 'columns'},
            ],
          }),
          200,
          headers: json,
        );
        final review = await api.preview(shop, utf8.encode(csv));
        await expectLater(review.confirm(), failClosed);
        expect(posts, hasLength(1));
        for (final r in [
          http.Response('', 302),
          http.Response(ok().body, 200),
          http.Response(' ' * 524289 + ok().body, 200, headers: json),
          http.Response('{}', 200, headers: json),
        ]) {
          reply = (_) async => r;
          await expectLater(api.preview(shop, utf8.encode(csv)), failClosed);
        }
        reply = (_) async => ok();
        final good = await api.preview(shop, utf8.encode(csv));
        reply = (_) async =>
            http.Response('{"ids":["wrong"]}', 201, headers: json);
        await expectLater(good.confirm(), failClosed);
        reply = (_) async => http.Response('private', 409);
        await expectLater(
          good.confirm(),
          throwsA(isA<AuthFailure>().having((e) => e.status, 'status', 409)),
        );
      });
      test('close or lock drops pending reply', () async {
        final started = Completer<void>();
        final pending = Completer<http.Response>();
        reply = (_) {
          started.complete();
          return pending.future;
        };
        final future = api.preview(shop, utf8.encode(csv));
        await started.future;
        if (native) {
          active = false;
        } else {
          close();
        }
        pending.complete(ok());
        await expectLater(future, failClosed);
      });
    });
  }
}
