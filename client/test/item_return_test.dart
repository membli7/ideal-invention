import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/sales/credit_preview.dart';
import 'package:ideal_invention/features/sales/item_return.dart';
import 'package:ideal_invention/features/sales/receipt.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const sale = '22345678-1234-4234-8234-123456789abc';
  const product = '32345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');
  Future<SaleReceipt> load([String scope = shop, bool discounted = false]) =>
      ReceiptQuery(scope, sale).read(
        MockClient(
          (_) async => http.Response(
            jsonEncode({
              'id': sale,
              'kind': 'items',
              'sold_at': '2026-12-31T23:01:02+00:00',
              'cash_cents': discounted ? '1' : '1550',
              'mpesa_cents': discounted ? '0' : '1000',
              'total_cents': discounted ? '1' : '2550',
              'lines': [
                {
                  'product_id': product,
                  'name_en': 'Tea',
                  'name_sw': 'Chai',
                  'unit': 'kg',
                  'quantity_thousandths': '1000',
                  'unit_price_cents': '2550',
                  'discount_cents': discounted ? '2549' : '0',
                  'revenue_cents': discounted ? '1' : '2550',
                },
              ],
            }),
            200,
            headers: {'content-type': 'application/json'},
          ),
        ),
        origin,
      );

  test('Android verifies credit preview identity, bounds and zero debt on later refunds', () async {
    final tokens = AndroidTokens('a' * 43, 'b' * 43);
    const fields = {
      'sale_id': sale,
      'product_id': product,
      'quantity_thousandths': '500',
      'debt_reduction_cents': '0',
      'refund_cents': '1275',
      'cash_limit_cents': '1275',
      'mpesa_limit_cents': '0',
    };
    Map<String, Object> change = {};
    final api = AndroidAuthApi(
      origin,
      MockClient((r) async {
        expect(r.method, 'GET');
        expect(r.followRedirects, isFalse);
        expect(r.headers['authorization'], 'Bearer ${tokens.access}');
        final preview = r.url.path.endsWith('/return-preview/$product');
        return http.Response(
          jsonEncode(
            preview
                ? {...fields, ...change}
                : {
                    'id': sale,
                    'kind': 'item_credit',
                    'sold_at': '2026-12-31T23:01:02+00:00',
                    'cash_cents': '1275',
                    'credit_cents': '1275',
                    'mpesa_cents': '0',
                    'total_cents': '2550',
                    'lines': [
                      {
                        'product_id': product,
                        'name_en': 'Tea',
                        'name_sw': 'Chai',
                        'unit': 'kg',
                        'quantity_thousandths': '1000',
                        'unit_price_cents': '2550',
                        'discount_cents': '0',
                        'revenue_cents': '2550',
                      },
                    ],
                  },
          ),
          200,
          headers: {'content-type': 'application/json'},
        );
      }),
    );
    final receipt = await api.receipt(tokens, const ReceiptQuery(shop, sale));
    final line = receipt.lines!.single;
    final query = PreviewQuery(receipt, line, '0.5');
    for (final bad in <Map<String, Object>>[
      {'product_id': shop},
      {'sale_id': shop},
      {'quantity_thousandths': '501'},
      {'refund_cents': '01275'},
      {'refund_cents': 1275},
      {'debt_reduction_cents': '1'},
      {'cash_limit_cents': '1274'},
      {'mpesa_limit_cents': '1'},
      {'customer_id': shop},
    ]) {
      change = bad;
      await expectLater(
        api.previewReturn(tokens, query),
        throwsA(isA<AuthFailure>()),
      );
    }
    change = {};
    final preview = await api.previewReturn(tokens, query);
    ItemReturn build(String qty, CreditPreview? approved) => ItemReturn(
      receipt,
      line,
      Disposition.discarded,
      quantity: qty,
      cash: '12.75',
      mpesa: '0',
      preview: approved,
    );
    expect(() => build('0.5', null), throwsFormatException);
    expect(() => build('1', preview), throwsFormatException);
    expect(build('0.5', preview).data['debt_reduction_cents'], '0');
  });

  test(
    'permit cumulative cent differences without guessing prior returns',
    () async {
      final receipt = await load(shop, true);
      ItemReturn build(String value) => ItemReturn(
        receipt,
        receipt.lines!.single,
        Disposition.resalable,
        quantity: '0.5',
        cash: value,
        mpesa: '0',
      );
      expect(build('0').data['cash_cents'], '0');
      expect(build('0.01').data['cash_cents'], '1');
      expect(() => build('0.02'), throwsFormatException);
    },
  );

  test('both dispositions bind shop, original receipt and line without private fields', () async {
    final receipt = await load();
    for (final kind in Disposition.values) {
      final request = ItemReturn(
        receipt,
        receipt.lines!.single,
        kind,
        quantity: '0.5',
        cash: '2.75',
        mpesa: '10',
      );
      expect(request.path, '/shops/$shop/sales/returns');
      expect(request.data, {
        'request_id': request.id,
        'sale_id': sale,
        'product_id': product,
        'quantity_thousandths': '500',
        'cash_cents': '275',
        'mpesa_cents': '1000',
        'disposition': kind == Disposition.resalable
            ? 'resalable'
            : 'discarded',
      });
      expect(() => request.data.clear(), throwsUnsupportedError);
    }
  });

  test(
    'reject a line from another shop, impossible quantities and tender',
    () async {
      final receipt = await load();
      final other = await load(product);
      ItemReturn build(
        String qty,
        String cash,
        String mpesa, [
        ReceiptLine? row,
      ]) => ItemReturn(
        receipt,
        row ?? receipt.lines!.single,
        Disposition.discarded,
        quantity: qty,
        cash: cash,
        mpesa: mpesa,
      );
      expect(
        () => build('1', '15.50', '10', other.lines!.single),
        throwsFormatException,
      );
      for (final bad in [
        '0',
        '1.001',
        '-1',
        '00',
        '0.0001',
        '1e0',
        '9007199254740.992',
      ]) {
        expect(() => build(bad, '0', '0'), throwsFormatException);
      }
      expect(() => build('1', '15.51', '0'), throwsFormatException);
      expect(() => build('1', '0', '10.01'), throwsFormatException);
      expect(() => build('1', '15.50', '9.99'), throwsFormatException);
      expect(() => build('0.1', '-1', '0'), throwsFormatException);
    },
  );

  test('uncertain response keeps the operation key and a closed session cannot post', () async {
    final receipt = await load();
    final write = ItemReturn(
      receipt,
      receipt.lines!.single,
      Disposition.resalable,
      quantity: '1',
      cash: '15.50',
      mpesa: '10',
    );
    final tokens = AndroidTokens('a' * 43, 'b' * 43);
    final csrf = 'c' * 32;
    for (final native in [false, true]) {
      var active = true;
      final bodies = <String>[];
      final client = MockClient((r) async {
        expect(r.followRedirects, isFalse);
        if (r.url.path == '/auth/csrf')
          return http.Response(
            '',
            204,
            headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
          );
        expect(r.url.path, write.path);
        expect(r.method, 'POST');
        expect(r.headers['x-csrftoken'], csrf);
        expect(
          r.headers['authorization'],
          native ? 'Bearer ${tokens.access}' : null,
        );
        bodies.add(r.body);
        if (bodies.length == 1) throw http.ClientException('lost response');
        return http.Response(
          jsonEncode({'id': bodies.length == 2 ? sale : write.id}),
          201,
          headers: {'content-type': 'application/json'},
        );
      });
      final browser = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
      final android = AndroidAuthApi(origin, client);
      Future<void> post() => native
          ? android.postReturn(tokens, write, active: () => active)
          : browser.postReturn(write);
      await expectLater(post(), throwsA(isA<AuthFailure>()));
      await expectLater(post(), throwsA(isA<AuthFailure>()));
      await post();
      active = false;
      if (!native) browser.close();
      await expectLater(post(), throwsA(isA<AuthFailure>()));
      expect(bodies, List.filled(3, jsonEncode(write.data)));
    }
  });
}
