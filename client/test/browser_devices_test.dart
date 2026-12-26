import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';

void main() {
  const here = '12345678-1234-4567-8123-123456789abc';
  const other = '12345678-1234-4567-9123-123456789abc';
  const time = '2026-12-24T21:00:00.123Z';
  const active = {'id': here, 'created_at': time, 'current': true};
  const second = {
    'id': other,
    'created_at': '2026-12-24T20:00:00Z',
    'current': false,
  };
  final origin = Uri.parse('https://shop.example.test');
  final requests = <http.Request>[];
  late BrowserAuthApi api;
  late Future<http.Response> Function() list;
  final failure = throwsA(isA<AuthFailure>());
  final csrf = 'a' * 32;
  http.Response devices(Object body) => http.Response(
    jsonEncode(body),
    200,
    headers: {'content-type': 'application/json'},
  );
  setUp(() {
    requests.clear();
    list = () async => devices({
      'devices': [active, second],
    });
    api = BrowserAuthApi(
      origin,
      MockClient((r) async {
        requests.add(r);
        if (r.url.path == '/auth/devices') return list();
        return http.Response('', 204);
      }),
      () => 'csrftoken=$csrf',
    );
  });
  tearDown(() => api.close());

  test(
    'recovers the current device after a lost login response without replay',
    () async {
      var attempts = 0;
      final lost = BrowserAuthApi(
        origin,
        MockClient((r) async {
          if (r.url.path == '/auth/otp/verify') {
            attempts++;
            throw http.ClientException('unavailable');
          }
          if (r.url.path == '/auth/devices') return list();
          return http.Response('', 204);
        }),
        () => 'csrftoken=$csrf',
      );
      addTearDown(lost.close);
      await expectLater(
        lost.verify(LoginChallenge('07' + '0' * 8), '1' * 6),
        failure,
      );
      final result = await lost.devices();
      expect(result.length, 2);
      expect(result.singleWhere((d) => d.current).id, here);
      expect(result.first.createdAt, DateTime.utc(2026, 12, 24, 21, 0, 0, 123));
      expect(result.last.createdAt.isUtc, isTrue);
      expect(attempts, 1);
    },
  );
  test('only a 401 means signed out', () async {
    list = () async => http.Response('', 401);
    expect(await api.devices(), isEmpty);
    for (final status in [204, 302, 403, 500]) {
      list = () async => http.Response('', status);
      await expectLater(api.devices(), failure);
    }
  });
  test(
    'revoke uses only parsed UUIDs, empty JSON and fresh CSRF even for self',
    () async {
      final result = await api.devices();
      await api.revoke(result.last);
      await api.revoke(result.first);
      expect(requests.map((r) => r.url.path), [
        '/auth/devices',
        '/auth/csrf',
        '/auth/devices/$other/revoke',
        '/auth/csrf',
        '/auth/devices/$here/revoke',
      ]);
      for (final req in requests) {
        expect(req.url.origin, origin.origin);
        expect(req.followRedirects, isFalse);
        expect(req.headers.containsKey('authorization'), isFalse);
        if (req.url.path.endsWith('/revoke')) {
          expect(req.method, 'POST');
          expect(req.headers['x-csrftoken'], csrf);
          expect(req.body, '{}');
        } else {
          expect(req.method, 'GET');
          expect(req.body, isEmpty);
        }
      }
    },
  );
  test('invalid or ambiguous device lists never open a session', () async {
    for (final data in [
      [],
      [second],
      [active, active],
      [
        active,
        {...second, 'current': true},
      ],
      [
        active,
        {...second, 'id': here},
      ],
      [
        {...active, 'extra': true},
      ],
      [
        {...active, 'current': 1},
      ],
      [
        {...active, 'id': '../logout'},
      ],
      [
        {...active, 'created_at': '2026-02-31T00:00:00Z'},
      ],
      [
        {...active, 'created_at': '2026-12-24T00:00:00'},
      ],
      [active, null],
    ]) {
      list = () async => devices({'devices': data});
      await expectLater(api.devices(), failure);
    }
    for (final response in [
      http.Response('{"devices":[]}', 200),
      devices({
        'devices': [active],
        'extra': true,
      }),
      http.Response('!', 200, headers: {'content-type': 'application/json'}),
      http.Response(
        ' ' * 65536 +
            jsonEncode({
              'devices': [active],
            }),
        200,
        headers: {'content-type': 'application/json'},
      ),
      http.Response(
        jsonEncode({
          'devices': [active],
        }),
        200,
        headers: {'content-type': 'text/html'},
      ),
    ]) {
      list = () async => response;
      await expectLater(api.devices(), failure);
    }
  });
  test('overlap is denied and late reads after close are discarded', () async {
    final pending = Completer<http.Response>();
    list = () => pending.future;
    final reading = api.devices();
    await expectLater(api.logout(), failure);
    api.close();
    pending.complete(
      devices({
        'devices': [active],
      }),
    );
    await expectLater(reading, failure);
    expect(requests.length, 1);
  });
}
