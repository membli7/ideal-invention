import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/catalog/product_photo.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const product = '22345678-1234-4234-8234-123456789abc';
  const path = '/shops/$shop/products/$product/photo';
  const link = '$path?ticket=$product%3Aabc%3Adef-ghi';
  const query = ProductPhoto(shop, product);
  const json = {'content-type': 'application/json'};
  const jpeg = {'content-type': 'image/jpeg'};
  const bytes = [255, 216, 0, 255, 217];
  final origin = Uri.parse('https://shop.example.test:8443');
  final rejected = throwsA(isA<AuthFailure>());

  for (final android in [true, false]) {
    group(android ? 'Android' : 'web', () {
      late Future<Uint8List> Function(ProductPhoto) read;
      late void Function() close;
      late Future<http.Response> Function(http.Request) reply;
      final calls = <http.Request>[];
      bool active = true;
      http.Response url(String value) =>
          http.Response(jsonEncode({'url': value}), 200, headers: json);
      setUp(() {
        active = true;
        calls.clear();
        reply = (r) async => r.url.hasQuery
            ? http.Response.bytes(bytes, 200, headers: jpeg)
            : url(link);
        final client = MockClient((r) async {
          calls.add(r);
          expect(r.method, 'GET');
          expect(r.url.origin, origin.origin);
          expect(r.url.path, path);
          expect(r.followRedirects, isFalse);
          expect(
            r.headers['authorization'],
            android ? 'Bearer ${'a' * 43}' : isNull,
          );
          return reply(r);
        });
        if (android) {
          final api = AndroidAuthApi(origin, client);
          close = api.close;
          read = (q) => api.photo(
            AndroidTokens('a' * 43, 'b' * 43),
            q,
            active: () => active,
          );
        } else {
          final api = BrowserAuthApi(origin, client, () => '');
          close = api.close;
          read = api.photo;
        }
      });
      tearDown(() => close());
      test('fetch only signed bytes on the selected product', () async {
        expect(await read(query), bytes);
        expect(calls.map((r) => r.url.toString()), [
          '$origin$path',
          '$origin$link',
        ]);
      });
      test('never follow foreign, malformed or oversized links', () async {
        for (final value in [
          'https://other.example.test$link',
          '//$link',
          link.replaceFirst(shop, product),
          '$link&ticket=x',
          '$link#other',
          '$link%0A',
          '$link${'x' * 500}',
          '$path?ticket=',
        ]) {
          reply = (_) async => url(value);
          final before = calls.length;
          await expectLater(read(query), rejected);
          expect(calls.length, before + 1);
        }
        calls.clear();
        await expectLater(read(const ProductPhoto(shop, '../')), rejected);
        expect(calls, isEmpty);
      });
      test('reject invalid media, wrong status and excessive bytes', () async {
        for (final response in [
          http.Response.bytes(bytes, 200, headers: json),
          http.Response.bytes(bytes, 302, headers: jpeg),
          http.Response.bytes(List.filled(524289, 0), 200, headers: jpeg),
          http.Response('unsafe', 200, headers: jpeg),
        ]) {
          reply = (r) async => r.url.hasQuery ? response : url(link);
          await expectLater(read(query), rejected);
        }
      });
      test('session loss before second GET stops the request', () async {
        reply = (_) async {
          if (android) {
            active = false;
          } else {
            close();
          }
          return url(link);
        };
        await expectLater(read(query), rejected);
        expect(calls, hasLength(1));
      });
    });
  }
}
