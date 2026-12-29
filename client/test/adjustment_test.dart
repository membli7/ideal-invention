import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/purchases/adjustment.dart';
import 'package:ideal_invention/features/purchases/stock_page.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const product = '22345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');
  Future<StockItem> item({
    bool owner = true,
    String sequence = '9223372036854775806',
  }) async {
    final client = MockClient(
      (_) async => http.Response(
        jsonEncode({
          'stock': [
            {
              'id': product,
              'unit': 'kg',
              'name_en': 'Tea',
              'name_sw': 'Chai',
              'quantity_thousandths': '1000',
              'negative': false,
              'sell_price_cents': '200',
              if (owner) ...{
                'sequence': sequence,
                'reorder_thousandths': '0',
                'value_cents': '123',
              },
            },
          ],
          'next': null,
        }),
        200,
        headers: {'content-type': 'application/json'},
      ),
    );
    return (await StockQuery(
      shop,
      owner: owner,
    ).read(client, origin)).stock.single;
  }

  test('counts replace quantity and losses use positive thousandths', () async {
    final row = await item();
    for (final reason in AdjustmentReason.values) {
      final change = Adjustment(row, reason, '1.125');
      expect(change.path, '/shops/$shop/adjustments');
      expect(change.data, {
        'request_id': change.id,
        'product_id': product,
        'unit': 'kg',
        'reason': reason.name,
        'sequence': '9223372036854775806',
        'quantity_thousandths': '1125',
      });
      expect(change.after, reason == AdjustmentReason.count ? 1125 : -125);
      expect(() => change.data.clear(), throwsUnsupportedError);
      expect(change.id, isNot(Adjustment(row, reason, '1.125').id));
    }
    expect(Adjustment(row, AdjustmentReason.count, '0').after, 0);
    expect(Adjustment(row, AdjustmentReason.theft, '0.001').after, 999);
    expect(
      Adjustment(row, AdjustmentReason.count, '9007199254740.991').after,
      9007199254740991,
    );
  });
  test(
    'staff, exhausted sequence and ambiguous quantities are rejected',
    () async {
      for (final row in [
        await item(owner: false),
        await item(sequence: '9223372036854775807'),
      ]) {
        expect(
          () => Adjustment(row, AdjustmentReason.count, '2'),
          throwsFormatException,
        );
      }
      final row = await item();
      for (final bad in [
        '',
        '0',
        '0.000',
        '-1',
        '01',
        ' 1',
        '1.',
        '1.0001',
        '1e2',
        '9007199254740.992',
      ]) {
        expect(
          () => Adjustment(row, AdjustmentReason.damage, bad),
          throwsFormatException,
          reason: bad,
        );
      }
    },
  );
  test('browser and Android retry the exact request with CSRF and reject wrong acknowledgments', () async {
    final change = Adjustment(await item(), AdjustmentReason.expiry, '0.5');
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
          jsonEncode({'id': calls == 1 ? product : change.id}),
          201,
          headers: {'content-type': 'application/json'},
        );
      });
      final browser = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
      final android = AndroidAuthApi(origin, client);
      Future<void> send() => native
          ? android.adjust(tokens, change, active: () => active)
          : browser.adjust(change);
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      await send();
      active = false;
      if (!native) browser.close();
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      expect(calls, 2);
    }
  });
}
