import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';

void main() {
  final origin = Uri.parse('https://shop.example.test:8443');
  final csrf = 'c' * 32;
  final phone = '07' + '0' * 8;
  final code = '0' * 6;
  final pair = AndroidTokens('a' * 43, 'b' * 43);
  final proof = jsonEncode({'access': pair.access, 'refresh': pair.refresh});
  final replacement = jsonEncode({'access': 'e' * 43, 'refresh': 'f' * 43});
  final failure = throwsA(isA<AuthFailure>());
  http.Response bootstrap() => http.Response(
    '',
    204,
    headers: {'set-cookie': 'csrftoken=$csrf; Path=/; Secure; SameSite=Lax'},
  );
  http.Response success(String body) =>
      http.Response(body, 200, headers: {'content-type': 'application/json'});
  AndroidAuthApi api(MockClientHandler fn) =>
      AndroidAuthApi(origin, MockClient(fn));

  test('rejects insecure or ambiguous origins before any request', () {
    for (final url in [
      'http://shop.example.test',
      '/relative',
      'https://name@shop.example.test',
      'https://shop.example.test/path',
      'https://shop.example.test?x',
      'https://shop.example.test#x',
    ]) {
      expect(
        () => AndroidAuthApi(
          Uri.parse(url),
          MockClient((_) async => fail('network')),
        ),
        throwsArgumentError,
      );
    }
  });

  test(
    'send retries reuse their UUID and each explicit guess has a new ID',
    () async {
      final posts = <Map>[];
      final client = api((req) async {
        expect(req.url.origin, origin.origin);
        expect(req.url.hasQuery, isFalse);
        expect(req.followRedirects, isFalse);
        expect(req.headers.containsKey('authorization'), isFalse);
        if (req.method == 'GET') {
          expect(req.url.path, '/auth/csrf');
          expect(req.headers.containsKey('cookie'), isFalse);
          return bootstrap();
        }
        expect(req.method, 'POST');
        expect(req.headers['origin'], origin.origin);
        expect(req.headers['x-csrftoken'], csrf);
        expect(req.headers['cookie'], 'csrftoken=$csrf');
        expect(req.headers['content-type'], startsWith('application/json'));
        final body = jsonDecode(req.body) as Map;
        posts.add(body);
        if (req.url.path == '/auth/otp/request') return http.Response('', 202);
        expect(req.url.path, '/auth/android/verify');
        if (posts.length == 3) return http.Response('', 401);
        return success(proof);
      });
      final challenge = LoginChallenge(phone);
      await client.request(challenge);
      await client.request(challenge);
      await expectLater(
        client.verify(challenge, code),
        throwsA(isA<AuthFailure>().having((e) => e.status, 'status', 401)),
      );
      final tokens = await client.verify(challenge, code);
      expect(tokens.access, pair.access);
      expect(tokens.refresh, pair.refresh);
      expect(posts[0], posts[1]);
      expect(posts[0].keys, unorderedEquals(['phone', 'request_id']));
      expect(posts[0]['phone'], phone);
      expect(posts[2]['request_id'], posts[0]['request_id']);
      expect(posts[3]['attempt_id'], isNot(posts[2]['attempt_id']));
      expect(posts[3]['code'], code);
      expect(
        posts[3].keys,
        unorderedEquals(['phone', 'request_id', 'attempt_id', 'code']),
      );
      for (final id in [posts[0]['request_id'], posts[3]['attempt_id']]) {
        expect(
          id,
          matches(
            RegExp(
              r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
            ),
          ),
        );
      }
      expect(challenge.toString(), isNot(contains(phone)));
    },
  );

  test('invalid phone and OTP do not open a connection', () async {
    for (final invalid in [
      '',
      '0' * 30,
      '+1',
      '07  ' + '0' * 8,
      phone + '\n',
    ]) {
      expect(() => LoginChallenge(invalid), throwsFormatException);
    }
    final client = api((_) async => fail('network'));
    for (final invalid in ['', 'a' * 6, '0' * 7]) {
      await expectLater(client.verify(LoginChallenge(phone), invalid), failure);
    }
  });

  test(
    'missing, malformed, insecure and redirected CSRF never allow POST',
    () async {
      for (final response in [
        http.Response('', 307),
        http.Response('', 204),
        for (final cookie in [
          'csrftoken=$csrf; Path=/',
          'csrftoken=invalid; Secure; Path=/',
          'foreign=$csrf; Secure; Path=/',
          'csrftoken=$csrf; Secure; Domain=example.test; Path=/',
        ])
          http.Response('', 204, headers: {'set-cookie': cookie}),
      ]) {
        final methods = <String>[];
        final client = api((r) async {
          methods.add(r.method);
          return response;
        });
        await expectLater(client.request(LoginChallenge(phone)), failure);
        expect(methods, ['GET']);
      }
    },
  );

  test(
    'rejects altered, oversized, wrong type and redirected replies',
    () async {
      for (final response in [
        success('[]'),
        success('!'),
        success(proof + ' ' * 1024),
        success('{}'),
        success(
          jsonEncode({
            'access': pair.access,
            'refresh': pair.refresh,
            'extra': true,
          }),
        ),
        http.Response(proof, 200),
        http.Response(
          '',
          307,
          headers: {'location': 'https://other.example.test/'},
        ),
      ]) {
        final client = api(
          (r) async => r.method == 'GET' ? bootstrap() : response,
        );
        await expectLater(client.verify(LoginChallenge(phone), code), failure);
      }
    },
  );

  test('rotation and logout send the correct bearer with empty JSON', () async {
    final client = api((r) async {
      if (r.method == 'GET') return bootstrap();
      expect(r.followRedirects, isFalse);
      expect(r.body, '{}');
      expect(r.headers['x-csrftoken'], csrf);
      if (r.url.path == '/auth/android/refresh') {
        expect(r.headers['authorization'], 'Bearer ${pair.refresh}');
        return success(replacement);
      }
      expect(r.url.path, '/auth/android/logout');
      expect(r.headers['authorization'], 'Bearer ${'e' * 43}');
      return http.Response('', 204);
    });
    final next = await client.rotate(pair);
    expect(next.access, 'e' * 43);
    await client.logout(next);
  });

  test(
    'a lost rotation reply never leaks platform details or retries',
    () async {
      var sends = 0;
      final client = api((r) async {
        if (r.method == 'GET') return bootstrap();
        sends++;
        throw TimeoutException(pair.refresh);
      });
      await expectLater(
        client.rotate(pair),
        throwsA(
          isA<AuthFailure>().having(
            (e) => e.toString(),
            'diagnostics',
            isNot(contains(pair.refresh)),
          ),
        ),
      );
      await expectLater(client.rotate(pair), failure);
      expect(sends, 1);
    },
  );

  test('overlap does not submit the refresh credential twice', () async {
    final started = Completer<void>();
    final response = Completer<http.Response>();
    var sends = 0;
    final client = api((r) async {
      if (r.method == 'GET') return bootstrap();
      if (++sends > 1) return http.Response('', 401);
      started.complete();
      return response.future;
    });
    final first = client.rotate(pair);
    await started.future;
    await expectLater(client.rotate(pair), failure);
    response.complete(success(replacement));
    await first;
    expect(sends, 1);
  });

  testWidgets('the transport deadline stops a stalled bootstrap', (
    tester,
  ) async {
    final stalled = Completer<http.Response>();
    final client = api((_) => stalled.future);
    final check = expectLater(client.request(LoginChallenge(phone)), failure);
    await tester.pump(const Duration(seconds: 16));
    await check;
    client.close();
  });
  test('unchanged credentials cannot complete rotation', () async {
    final client = api(
      (r) async => r.method == 'GET' ? bootstrap() : success(proof),
    );
    await expectLater(client.rotate(pair), failure);
  });
  test('logout prevents later rotation on the same client', () async {
    final paths = <String>[];
    final client = api((r) async {
      paths.add(r.url.path);
      if (r.method == 'GET') return bootstrap();
      return http.Response('', 204);
    });
    await client.logout(pair);
    await expectLater(client.rotate(pair), failure);
    expect(paths, ['/auth/csrf', '/auth/android/logout']);
  });
}
