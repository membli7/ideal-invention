import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';

void main() {
  final challenge = LoginChallenge('07' + '0' * 8);
  final first = 'a' * 32;
  final second = 'b' * 32;
  final code = '3' * 6;
  final sent = <http.Request>[];
  late String cookies;
  late BrowserAuthApi api;
  late Future<http.Response> Function(http.Request) reply;
  setUp(() {
    sent.clear();
    cookies = 'csrftoken=$first';
    reply = (r) async =>
        http.Response('', r.url.path == '/auth/otp/request' ? 202 : 204);
    api = BrowserAuthApi(
      Uri.parse('https://shop.example.test:8443'),
      MockClient((r) async {
        sent.add(r);
        expect(r.url.origin, 'https://shop.example.test:8443');
        expect(r.url.hasQuery, isFalse);
        expect(r.followRedirects, isFalse);
        for (final key in ['authorization', 'cookie', 'origin'])
          expect(r.headers.containsKey(key), isFalse);
        return reply(r);
      }),
      () => cookies,
    );
  });
  tearDown(() => api.close());

  test('browser supplies cookies, client reads only current CSRF after each bootstrap', () async {
    cookies = 'other=1; csrftoken=$first; next=2';
    await api.request(challenge);
    await api.request(challenge);
    await api.verify(challenge, code);
    cookies = 'csrftoken=$second';
    await api.logout();
    expect(sent.map((r) => r.url.path), [
      '/auth/csrf',
      '/auth/otp/request',
      '/auth/csrf',
      '/auth/otp/request',
      '/auth/csrf',
      '/auth/otp/verify',
      '/auth/csrf',
      '/auth/logout',
    ]);
    expect(sent[1].body, sent[3].body);
    expect(sent[5].headers['x-csrftoken'], first);
    expect(
      jsonDecode(sent[5].body)['request_id'],
      jsonDecode(sent[1].body)['request_id'],
    );
    expect(jsonDecode(sent[5].body)['code'], code);
    expect(sent.last.headers['x-csrftoken'], second);
    expect(sent.last.body, '{}');
    expect(sent.last.headers['content-type'], 'application/json');
  });
  test('only HTTPS origins without paths, user info or query are accepted', () {
    for (final v in [
      'http://shop.example.test',
      'https://shop.example.test/a',
      'https://user@shop.example.test',
      'https://shop.example.test/?a',
      'https://shop.example.test/#b',
    ]) {
      expect(
        () => BrowserAuthApi(
          Uri.parse(v),
          MockClient((r) => reply(r)),
          () => cookies,
        ),
        throwsArgumentError,
      );
    }
  });
  test(
    'missing, malformed and ambiguous cookies never result in a post',
    () async {
      for (final v in [
        '',
        'notcsrftoken=$first',
        'csrftoken=bad',
        'csrftoken=$first; csrftoken=$second',
        'csrftoken=$first; csrftoken=',
      ]) {
        cookies = v;
        await expectLater(api.request(challenge), throwsA(isA<AuthFailure>()));
      }
      expect(sent.every((r) => r.method == 'GET'), isTrue);
    },
  );
  test(
    'unexpected redirect, error and body never imply successful login',
    () async {
      for (final status in [302, 401, 403, 503, 204]) {
        reply = (r) async => r.method == 'GET'
            ? http.Response('', 204)
            : http.Response('untrusted', status);
        await expectLater(
          api.verify(challenge, code),
          throwsA(isA<AuthFailure>()),
        );
      }
      expect(sent.length, 10);
    },
  );
  test(
    'bad code, parallel operations and closing during bootstrap fail closed',
    () async {
      await expectLater(
        api.verify(challenge, 'abc'),
        throwsA(isA<AuthFailure>()),
      );
      expect(sent, isEmpty);
      final boot = Completer<http.Response>();
      reply = (r) => boot.future;
      final request = api.request(challenge);
      await expectLater(api.request(challenge), throwsA(isA<AuthFailure>()));
      api.close();
      boot.complete(http.Response('', 204));
      await expectLater(request, throwsA(isA<AuthFailure>()));
      expect(sent.length, 1);
    },
  );
  test('storage policy failures never expose raw script errors', () async {
    final client = BrowserAuthApi(
      Uri.parse('https://shop.example.test'),
      MockClient((r) async {
        expect(r.method, 'GET');
        return http.Response('', 204);
      }),
      () => throw StateError('private browser detail'),
    );
    addTearDown(client.close);
    await expectLater(client.logout(), throwsA(isA<AuthFailure>()));
  });
  testWidgets('stalled bootstrap times out without a POST', (t) async {
    final stalled = BrowserAuthApi(
      Uri.parse('https://shop.example.test:8443'),
      MockClient((r) {
        sent.add(r);
        return Completer<http.Response>().future;
      }),
      () => cookies,
    );
    addTearDown(stalled.close);
    final check = expectLater(stalled.logout(), throwsA(isA<AuthFailure>()));
    await t.pump(const Duration(seconds: 16));
    await check;
    expect(sent.length, 1);
    final req = sent.single;
    expect(req.method, 'GET');
    expect(req.url.toString(), 'https://shop.example.test:8443/auth/csrf');
    expect(req.followRedirects, isFalse);
    for (final key in ['authorization', 'cookie', 'origin'])
      expect(req.headers.containsKey(key), isFalse);
  });
}
