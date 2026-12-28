import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/catalog/photo_write.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '22345678-1234-4234-8234-123456789abc';
  const jpg = [255, 216, 0, 255, 217];
  final origin = Uri.parse('https://shop.example.test');
  final failure = throwsA(isA<AuthFailure>());
  PhotoWrite prepare({
    String s = shop,
    String p = id,
    int v = 3,
    List<int> data = jpg,
  }) => PhotoWrite(s, p, v, Uint8List.fromList(data));
  test(
    'reject invalid paths, version, envelope and size before networking',
    () {
      for (final invalid in [
        () => prepare(s: '../'),
        () => prepare(p: '../'),
        () => prepare(v: 0),
        () => prepare(v: 9007199254740991),
        () => prepare(data: [1, 2, 3]),
        () => prepare(data: [255, 216, ...Uint8List(2097152), 255, 217]),
      ]) {
        expect(invalid, throwsFormatException);
      }
    },
  );
  for (final native in [true, false]) {
    group(native ? 'Android' : 'web', () {
      late Future<void> Function(PhotoWrite) send;
      late Future<http.Response> Function() reply;
      final posts = <http.Request>[];
      final csrf = 'z' * 32;
      bool active = true;
      bool lock = false;
      http.Response receipt({
        Object version = 4,
        String photo = id,
        String type = 'application/json',
      }) => http.Response(
        jsonEncode({'id': photo, 'version': version}),
        201,
        headers: {'content-type': type},
      );
      setUp(() {
        posts.clear();
        active = true;
        lock = false;
        reply = () async => receipt();
        final client = MockClient((r) async {
          expect(r.url.origin, origin.origin);
          expect(r.followRedirects, isFalse);
          if (r.method == 'GET') {
            expect(r.url.path, '/auth/csrf');
            if (lock) active = false;
            return http.Response(
              '',
              204,
              headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
            );
          }
          posts.add(r);
          expect(r.url.path, '/shops/$shop/products/$id/photo');
          expect(
            r.headers['authorization'],
            native ? 'Bearer ${'a' * 43}' : null,
          );
          expect(r.headers['x-csrftoken'], csrf);
          expect(r.headers['content-type'], 'image/jpeg');
          expect(r.headers['x-product-version'], '3');
          expect(
            r.headers['idempotency-key'],
            matches(RegExp(r'^[a-f0-9-]{36}$')),
          );
          return reply();
        });
        if (native) {
          final api = AndroidAuthApi(origin, client);
          addTearDown(api.close);
          send = (w) => api.writePhoto(
            AndroidTokens('a' * 43, 'b' * 43),
            w,
            active: () => active,
          );
        } else {
          final api = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
          addTearDown(api.close);
          send = api.writePhoto;
        }
      });
      test(
        'uncertain reply keeps exact bytes, product version and key',
        () async {
          final input = Uint8List.fromList(jpg);
          final upload = PhotoWrite(shop, id, 3, input);
          input.fillRange(0, input.length, 0);
          reply = () async => throw http.ClientException('unknown');
          await expectLater(send(upload), failure);
          expect(posts, hasLength(1));
          reply = () async => receipt();
          await send(upload);
          expect(posts[0].bodyBytes, jpg);
          expect(posts[1].bodyBytes, jpg);
          expect(
            posts[1].headers['idempotency-key'],
            posts.first.headers['idempotency-key'],
          );
          await send(prepare());
          expect(
            posts.last.headers['idempotency-key'],
            isNot(posts.first.headers['idempotency-key']),
          );
        },
      );
      test('malformed receipt and conflict never count as saved', () async {
        for (final invalid in [
          receipt(version: 3),
          receipt(photo: 'bad'),
          receipt(type: 'text/html'),
          receipt(photo: 'a' * 1200),
          http.Response(
            'x',
            201,
            headers: {'content-type': 'application/json'},
          ),
        ]) {
          reply = () async => invalid;
          await expectLater(send(prepare()), failure);
        }
        reply = () async => http.Response('', 409);
        await expectLater(
          send(prepare()),
          throwsA(isA<AuthFailure>().having((e) => e.status, 'status', 409)),
        );
      });
      if (native)
        test('lock after bootstrap cancels the POST', () async {
          lock = true;
          await expectLater(send(prepare()), failure);
          expect(posts, isEmpty);
        });
    });
  }
}
