import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/sales/amount_sale.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '22345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');

  test('exact KES for each tender and split, even above web int precision', () {
    final cash = AmountSale.cash(shop, '1.2');
    final mpesa = AmountSale.mpesa(shop, '0.01');
    final split = AmountSale.split(shop, '92233720368547758.07', '0.01');
    for (final (sale, total, notes, mobile) in [
      (cash, '120', '120', '0'),
      (mpesa, '1', '0', '1'),
      (split, '9223372036854775807', '1', '9223372036854775806'),
    ]) {
      expect(sale.path, '/shops/$shop/sales/amount');
      expect(
        sale.id,
        matches(
          RegExp(
            r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
          ),
        ),
      );
      expect(sale.data, {
        'request_id': sale.id,
        'amount_cents': total,
        'cash_cents': notes,
        'mpesa_cents': mobile,
      });
      expect(() => sale.data.clear(), throwsUnsupportedError);
    }
    expect(AmountSale.cash(shop, '1.2').id, isNot(cash.id));
  });

  test(
    'reject non-canonical amounts, invalid splits and foreign path segments',
    () {
      for (final bad in [
        '',
        '0',
        '0.00',
        '01',
        '-1',
        '1.',
        ' 1',
        '1\n',
        '١',
        '+1',
        '1.001',
        '92233720368547758.08',
      ]) {
        expect(
          () => AmountSale.cash(shop, bad),
          throwsFormatException,
          reason: bad,
        );
        expect(() => AmountSale.mpesa(shop, bad), throwsFormatException);
        expect(() => AmountSale.split(shop, '10', bad), throwsFormatException);
      }
      for (final part in ['10', '10.01']) {
        expect(() => AmountSale.split(shop, '10', part), throwsFormatException);
      }
      expect(() => AmountSale.cash('$shop/../other', '1'), throwsArgumentError);
    },
  );

  test('browser and Android retry the exact request with CSRF and reject wrong acknowledgments', () async {
    final change = AmountSale.split(shop, '3.01', '1');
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
          jsonEncode({'id': calls == 1 ? id : change.id}),
          201,
          headers: {'content-type': 'application/json'},
        );
      });
      final browser = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
      final android = AndroidAuthApi(origin, client);
      Future<void> send() => native
          ? android.postAmount(tokens, change, active: () => active)
          : browser.postAmount(change);
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      await send();
      active = false;
      if (!native) browser.close();
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      expect(calls, 2);
    }
  });
}
