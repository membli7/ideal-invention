import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';
import 'package:ideal_invention/features/sales/amount_sale.dart';
import 'package:ideal_invention/features/sales/item_sale.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '22345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');

  const second = '12345678-1234-4234-9234-123456789abc';
  ProductSummary product(String key, String cents, {bool owner = false}) =>
      ProductPage.decode(
        utf8.encode(
          jsonEncode({
            'products': [
              {
                'id': key,
                'name_en': 'Tea',
                'name_sw': 'Chai',
                'unit': 'kg',
                'barcode': '',
                'sell_price_cents': cents,
                if (owner) ...{'version': 1, 'reorder_thousandths': '0'},
              },
            ],
            'next': null,
          }),
        ),
        null,
      ).products.single;
  final tea = product(id, '101');
  final half = SaleLine(tea, '0.5');

  test('item credit must match the final discounted basket and customer', () {
    final owner = product(id, '101', owner: true);
    final line = SaleLine(owner, '0.5', discount: '0.01');
    final full = CreditDraft.forTotal(line.total, '', '')!;
    final sale = ItemSale.credit(shop, [line], second, full);
    expect(sale.creditCents, BigInt.from(50));
    expect(sale.cashCents, BigInt.zero);
    expect(sale.mpesaCents, BigInt.zero);
    expect(sale.data['credit_cents'], '50');
    expect(sale.data['customer_id'], second);
    expect(() => sale.data.clear(), throwsUnsupportedError);
    expect(
      () => ItemSale.credit(shop, [line], 'bad', full),
      throwsFormatException,
    );
    expect(
      () => ItemSale.credit(shop, [half], second, full),
      throwsFormatException,
    );
    expect(
      () => ItemSale.credit(shop, [SaleLine(tea, '0.49')], second, full),
      throwsFormatException,
    );
    final staffLine = SaleLine(tea, '0.5');
    final staffDraft = CreditDraft.forTotal(staffLine.total, '', '')!;
    expect(
      () => ItemSale.credit(shop, [staffLine], second, staffDraft),
      throwsFormatException,
    );
    expect(CreditDraft.forTotal(line.total, '0.5', '0.01'), isNull);
    expect(CreditDraft.forTotal(line.total, '', 'bad'), isNull);
    expect(CreditDraft.forTotal(BigInt.zero, '', ''), isNull);
    expect(CreditDraft.forTotal(BigInt.one << 63, '', ''), isNull);
  });

  test('merge repeated units before rounding and reject stale or excessive quantities', () {
    final extended = half.addUnit(tea);
    expect(extended.thousandths, 1500);
    expect(extended.total, BigInt.from(152));
    final small = product(id, '1');
    final full = SaleLine(small, '9007199254740.991');
    expect(() => full.addUnit(small), throwsFormatException);
    expect(() => half.addUnit(small), throwsFormatException);
    expect(() => half.addUnit(product(second, '101')), throwsFormatException);
    final owner = product(id, '101', owner: true);
    final row = SaleLine(owner, '1', discount: '0.11');
    expect(() => row.addUnit(tea), throwsFormatException);
    expect(row.addUnit(owner).total, BigInt.from(191));
  });

  test(
    'round each line half up, then apply owner discount without sending prices',
    () {
      final rows = [
        half,
        SaleLine(
          product(second, '101', owner: true),
          '0.500',
          discount: '0.01',
        ),
      ];
      final sale = ItemSale.split(shop, rows, '0.51');
      rows.clear();
      expect(sale.total, BigInt.from(101));
      expect(sale.path, '/shops/$shop/sales/items');
      expect(sale.data, {
        'request_id': sale.id,
        'cash_cents': '51',
        'mpesa_cents': '50',
        'lines': [
          for (final key in [id, second])
            {
              'product_id': key,
              'unit': 'kg',
              'quantity_thousandths': '500',
              'discount_cents': key == id ? '0' : '1',
            },
        ],
      });
      final lines = sale.data['lines']! as List<Map<String, String>>;
      expect(() => lines.first.clear(), throwsUnsupportedError);
      expect(() => lines.clear(), throwsUnsupportedError);
      expect(() => sale.data.clear(), throwsUnsupportedError);
      expect(ItemSale.cash(shop, [half]).cashCents, BigInt.from(51));
      expect(ItemSale.mpesa(shop, [half]).mpesaCents, BigInt.from(51));
    },
  );

  test(
    'retain precise extended prices and reject overflow on web and Android',
    () {
      final max = product(id, '9007199254740991');
      final line = SaleLine(max, '1024');
      expect(
        ItemSale.cash(shop, [line]).total.toString(),
        '9223372036854774784',
      );
      expect(() => SaleLine(max, '1024.001'), throwsFormatException);
      expect(
        () =>
            ItemSale.cash(shop, [line, SaleLine(product(second, '1024'), '1')]),
        throwsFormatException,
      );
    },
  );

  test(
    'reject invalid quantities, attendant discounts and duplicate items',
    () {
      for (final raw in [
        '0',
        '-1',
        '1.2345',
        '٠',
        '00',
        '1.',
        '1e5',
        '9007199254740.992',
      ]) {
        expect(() => SaleLine(tea, raw), throwsFormatException, reason: raw);
      }
      expect(() => SaleLine(tea, '1', discount: '0.01'), throwsFormatException);
      final owner = product(id, '101', owner: true);
      expect(
        () => SaleLine(owner, '1', discount: '1.02'),
        throwsFormatException,
      );
      expect(
        () => ItemSale.cash(shop, [SaleLine(owner, '1', discount: '1.01')]),
        throwsFormatException,
      );
      expect(() => ItemSale.cash(shop, [half, half]), throwsFormatException);
      expect(() => ItemSale.cash(shop, []), throwsFormatException);
      expect(() => ItemSale.split(shop, [half], '0.51'), throwsFormatException);
      expect(
        () => ItemSale.cash('$shop/../other', [half]),
        throwsArgumentError,
      );
    },
  );

  test('browser and Android retry the exact request with CSRF and reject wrong acknowledgments', () async {
    final change = ItemSale.split(shop, [half], '0.01');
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
          ? android.postItems(tokens, change, active: () => active)
          : browser.postItems(change);
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      await send();
      active = false;
      if (!native) browser.close();
      await expectLater(send(), throwsA(isA<AuthFailure>()));
      expect(calls, 2);
    }
  });
}
