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

  test('credit preview and post agree for full, partial and large amounts', () {
    for (final (total, cash, mobile, owed) in [
      ('0.01', '', '', '1'),
      ('1000.10', '0', '0.01', '100009'),
      ('92233720368547758.07', '0.02', '0.01', '9223372036854775804'),
    ]) {
      final draft = CreditDraft.parse(total, cash, mobile)!;
      expect(draft.unpaid.toString(), owed);
      expect(draft.sale(shop, id).data['credit_cents'], owed);
      expect(() => draft.sale(shop, 'bad'), throwsFormatException);
    }
    for (final value in ['1', '1.01', ' ', '0.000', '-1']) {
      expect(CreditDraft.parse('1', value, ''), isNull);
      expect(CreditDraft.parse('1', '', value), isNull);
    }
    expect(CreditDraft.parse('2', '1', '1'), isNull);
    expect(CreditDraft.parse('', '', ''), isNull);
  });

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

  test(
    'credit amounts must match the customer and explicit tender exactly',
    () {
      AmountSale sale({
        String customer = id,
        String cash = '0',
        String mpesa = '0.00',
        String credit = '5',
      }) => AmountSale.credit(
        shop,
        '5',
        customerId: customer,
        cash: cash,
        mpesa: mpesa,
        credit: credit,
      );
      final full = sale();
      expect(full.data, {
        'request_id': full.id,
        'amount_cents': '500',
        'cash_cents': '0',
        'mpesa_cents': '0',
        'credit_cents': '500',
        'customer_id': id,
      });
      expect(() => full.data.clear(), throwsUnsupportedError);
      final mixed = AmountSale.credit(
        shop,
        '92233720368547758.07',
        customerId: id,
        cash: '0.01',
        mpesa: '0.01',
        credit: '92233720368547758.05',
      );
      expect(mixed.data['credit_cents'], '9223372036854775805');
      expect(mixed.mpesaCents, BigInt.one);
      for (final bad in ['', '5.01', '-1', '01', '4.99', '0', '0.001']) {
        expect(() => sale(credit: bad), throwsFormatException);
      }
      expect(() => sale(cash: '5', credit: '0'), throwsFormatException);
      expect(() => sale(cash: '00'), throwsFormatException);
      expect(() => sale(mpesa: ''), throwsFormatException);
      expect(() => sale(customer: '../$id'), throwsFormatException);
      expect(() => sale(customer: id.toUpperCase()), throwsFormatException);
    },
  );

  test('browser and Android retry the exact request with CSRF and reject wrong acknowledgments', () async {
    for (final change in [
      AmountSale.split(shop, '3.01', '1'),
      AmountSale.credit(
        shop,
        '3.01',
        customerId: id,
        cash: '1',
        mpesa: '0.01',
        credit: '2',
      ),
    ]) {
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
    }
  });
}
