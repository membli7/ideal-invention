import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/ledger/openings.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '22345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');
  final query = OpeningQuery(shop);
  const row = {
    'id': id,
    'kind': 'bank',
    'cents': '-9223372036854775807',
    'reversed': false,
  };
  const json = {'content-type': 'application/json'};

  Future<Openings> read(List<Object?> rows) => query.read(
    MockClient(
      (r) async =>
          http.Response(jsonEncode({'openings': rows}), 200, headers: json),
    ),
    origin,
  );

  test('signed KES to exact cents, including web boundary', () async {
    final page = await read([]);
    for (final kind in OpeningKind.values) {
      for (final pair in {
        '0.01': '1',
        '-0.5': '-50',
        '100': '10000',
        '92233720368547758.07': '9223372036854775807',
      }.entries) {
        final write = page.open(kind, pair.key);
        expect(write.data, {
          'kind': kind.wire,
          'request_id': write.id,
          'cents': pair.value,
          'after_reversal': '',
        });
        expect(write.path, '/shops/$shop/opening-balances');
        expect(() => write.data.clear(), throwsUnsupportedError);
      }
    }
    for (final bad in [
      '0',
      '-0.00',
      '00',
      '1e4',
      '1.001',
      ' 1',
      '1.',
      '+4',
      '5\n',
      '-92233720368547758.08',
    ]) {
      expect(
        () => page.open(OpeningKind.bank, bad),
        throwsFormatException,
        reason: bad,
      );
    }
    expect(() => page.reverse(OpeningKind.bank), throwsStateError);
    expect(() => OpeningQuery('$shop/../another'), throwsArgumentError);
  });

  test('only a recorded cancellation permits correction', () async {
    final opened = await read([row]);
    expect(opened.amount(OpeningKind.bank).toString(), row['cents']);
    expect(() => opened.open(OpeningKind.bank, '1'), throwsStateError);
    final undo = opened.reverse(OpeningKind.bank);
    expect(undo.path, '/shops/$shop/opening-reversals');
    expect(undo.data, {'opening_id': id, 'request_id': undo.id});
    final cancelled = await read([
      {...row, 'id': undo.id, 'reversed': true, 'cents': null},
    ]);
    expect(cancelled.amount(OpeningKind.bank), isNull);
    expect(() => cancelled.reverse(OpeningKind.bank), throwsStateError);
    expect(
      cancelled.open(OpeningKind.bank, '1').data['after_reversal'],
      undo.id,
    );
  });

  test('reject ambiguous heads or imprecise data', () async {
    for (final rows in [
      [row, row],
      [
        row,
        {...row, 'kind': 'cash'},
      ],
      [
        {...row, 'extra': true},
      ],
      [
        {...row, 'kind': 'capital'},
      ],
      [
        {...row, 'id': 'bad'},
      ],
      [
        {...row, 'reversed': true},
      ],
      for (final v in [1, null, '0', '-0', '01', '-9223372036854775808'])
        [
          {...row, 'cents': v},
        ],
    ]) {
      await expectLater(read(rows), throwsA(isA<AuthFailure>()));
    }
  });
  test('browser and Android retry the exact request with CSRF and reject wrong acknowledgments', () async {
    final change = (await read([])).open(OpeningKind.cash, '0.01');
    final tokens = AndroidTokens('a' * 43, 'b' * 43);
    final csrf = 'c' * 32;
    for (final native in [false, true]) {
      int calls = 0;
      var active = true;
      final client = MockClient((r) async {
        expect(r.followRedirects, isFalse);
        if (r.url.path == '/auth/csrf')
          return http.Response(
            '',
            204,
            headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
          );
        if (r.method == "GET") {
          expect(r.url.path, change.path);
          expect(
            r.headers["authorization"],
            native ? "Bearer ${tokens.access}" : null,
          );
          return http.Response(
            jsonEncode({
              "openings": [row],
            }),
            200,
            headers: json,
          );
        }
        expect(r.method, 'POST');
        expect(r.url.path, change.path);
        expect(
          r.headers['authorization'],
          native ? 'Bearer ${tokens.access}' : null,
        );
        expect(r.headers['x-csrftoken'], csrf);
        expect(jsonDecode(r.body), change.data);
        calls++;
        return http.Response(
          jsonEncode({'id': calls == 1 ? id : change.id}),
          201,
          headers: {'content-type': 'application/json'},
        );
      });
      final browser = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
      final android = AndroidAuthApi(origin, client);
      final page = native
          ? await android.openings(tokens, query)
          : await browser.openings(query);
      expect(page.amount(OpeningKind.bank).toString(), row["cents"]);
      Future<void> send() => native
          ? android.postOpening(tokens, change, active: () => active)
          : browser.postOpening(change);
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      await send();
      active = false;
      if (!native) browser.close();
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      expect(calls, 2);
    }
  });
}
