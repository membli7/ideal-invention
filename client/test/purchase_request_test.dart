import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/purchases/assignment.dart';
import 'package:ideal_invention/features/purchases/order.dart';
import 'package:ideal_invention/features/purchases/stock_page.dart';
import 'package:ideal_invention/features/purchases/suppliers.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const other = '22345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');
  http.Response json(Object value, [int status = 200]) => http.Response.bytes(
    utf8.encode(jsonEncode(value)),
    status,
    headers: {'content-type': 'application/json'},
  );
  Future<StockItem> item({
    String store = shop,
    String id = shop,
    bool owner = true,
  }) async {
    final client = MockClient(
      (_) async => json({
        'stock': [
          {
            'id': id,
            'name_en': 'Tea',
            'name_sw': 'Chai',
            'unit': 'kg',
            'quantity_thousandths': '0',
            'negative': false,
            'sell_price_cents': '200',
            if (owner) ...{
              'sequence': '0',
              'reorder_thousandths': '0',
              'value_cents': '0',
            },
          },
        ],
        'next': null,
      }),
    );
    return (await StockQuery(
      store,
      owner: owner,
    ).read(client, origin)).stock.single;
  }

  Future<Supplier> supplier(String store) async {
    final client = MockClient(
      (_) async => json({
        'suppliers': [
          {'id': other, 'name': 'Milk'},
        ],
        'next': null,
      }),
    );
    return (await SupplierQuery(store).read(client, origin)).items.single;
  }

  const member = '32345678-1234-4234-8234-123456789abc';
  const user = '42345678-1234-4234-8234-123456789abc';
  const row = {
    'id': member,
    'user_id': user,
    'role': 'attendant',
    'active': true,
  };
  test('only active shop attendants can be selected for a purchase', () async {
    Future<RecipientPage> read(
      List<Object> rows, {
      String store = shop,
      String? next,
    }) => RecipientQuery(store, cursor: 'prev').read(
      MockClient((_) async => json({'memberships': rows, 'next': next})),
      origin,
    );
    final page = await read([
      row,
      {...row, 'id': shop, 'user_id': other, 'role': 'owner'},
    ], next: 'after');
    expect(page.next, 'after');
    expect(page.items.single.userId, user);
    expect(
      (await read([
        {...row, 'active': false},
      ])).items,
      isEmpty,
    );
    final order = OrderRequest.purchase([OrderLine(await item(), '1', '0')]);
    final wrong = await read([row], store: other);
    expect(() => Assignment(order, wrong.items.single), throwsFormatException);
    expect(
      () => Assignment(order.receipt(), page.items.single),
      throwsFormatException,
    );
    for (final rows in [
      [row, row],
      [
        row,
        {...row, 'id': other},
      ],
      [
        {...row, 'role': 'manager'},
      ],
      [
        {...row, 'active': 'true'},
      ],
      [
        {...row, 'phone': 'x'},
      ],
      [
        {...row, 'id': 'x'},
      ],
      [
        {...row, 'user_id': 'x'},
      ],
      List.filled(51, row),
    ]) {
      await expectLater(read(rows), throwsA(isA<AuthFailure>()));
    }
    await expectLater(read([row], next: 'prev'), throwsA(isA<AuthFailure>()));
  });
  test(
    'assign by membership, not user ID, and retry without disclosing cost',
    () async {
      final order = OrderRequest.purchase([
        OrderLine(await item(), '1', '11.35'),
      ]);
      final tokens = AndroidTokens('a' * 43, 'b' * 43);
      final csrf = 'c' * 32;
      for (final native in [true, false]) {
        final posts = <String>[];
        final client = MockClient((r) async {
          if (r.url.path == '/auth/csrf')
            return http.Response(
              '',
              204,
              headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
            );
          expect(
            r.headers['authorization'],
            native ? 'Bearer ${tokens.access}' : null,
          );
          expect(r.followRedirects, isFalse);
          if (r.method == 'GET') {
            expect(r.url.path, '/shops/$shop/memberships');
            expect(r.url.queryParameters, {'cursor': 'next:1'});
            return json({
              'memberships': [row],
              'next': null,
            });
          }
          expect(r.method, 'POST');
          expect(r.headers['x-csrftoken'], csrf);
          expect(r.url.path, '/shops/$shop/delivery-assignments');
          posts.add(r.body);
          return json({
            'id': posts.length == 1 ? user : jsonDecode(r.body)['request_id'],
          }, 201);
        });
        final android = AndroidAuthApi(origin, client);
        final browser = BrowserAuthApi(origin, client, () => 'csrftoken=$csrf');
        const query = RecipientQuery(shop, cursor: 'next:1');
        final page = native
            ? await android.recipients(tokens, query)
            : await browser.recipients(query);
        final write = Assignment(order, page.items.single);
        expect(() => write.data.clear(), throwsUnsupportedError);
        Future<void> send() => native
            ? android.assign(tokens, write, active: () => true)
            : browser.assign(write);
        await expectLater(send(), throwsA(isA<AuthFailure>()));
        await send();
        expect(posts, hasLength(2));
        expect(posts.last, posts.first);
        expect(jsonDecode(posts.first), {
          'purchase_id': order.id,
          'request_id': write.id,
          'recipient_id': member,
        });
      }
    },
  );
  test(
    'purchase totals add whole line costs, even above exact JS integer range',
    () async {
      final line = OrderLine(await item(), '1.500', '1.21');
      final second = OrderLine(
        await item(id: other),
        '0.001',
        '90071992547409.91',
      );
      final rows = [line, second];
      final order = OrderRequest.purchase(rows, supplier: await supplier(shop));
      rows.clear();
      expect(order.totalCents.toString(), '9007199254741112');
      expect(order.path, '/shops/$shop/purchases');
      expect(order.data, {
        'request_id': order.id,
        'supplier_id': other,
        'lines': [
          {
            'product_id': shop,
            'unit': 'kg',
            'quantity_thousandths': '1500',
            'cost_cents': '121',
          },
          {
            'product_id': other,
            'unit': 'kg',
            'quantity_thousandths': '1',
            'cost_cents': '9007199254740991',
          },
        ],
      });
      expect(() => order.data.clear(), throwsUnsupportedError);
      expect(
        () => (order.data['lines'] as List<Object>).clear(),
        throwsUnsupportedError,
      );
      expect(
        () =>
            ((order.data['lines'] as List<Object>).first as Map<String, String>)
                .clear(),
        throwsUnsupportedError,
      );
      expect(OrderRequest.purchase([line]).data['supplier_id'], '');
    },
  );
  test(
    'reject unauthorized, repeated and cross-shop lines before sending',
    () async {
      final stock = await item();
      final staff = await item(owner: false);
      final line = OrderLine(stock, '1', '0');
      final another = OrderLine(
        await item(store: other, id: other),
        '1',
        '0.50',
      );
      final wrong = await supplier(other);
      expect(() => OrderLine(staff, '1', '1'), throwsFormatException);
      for (final amount in ['0', '-1', '1.0011', '1e2', '9007199254740.992']) {
        expect(() => OrderLine(stock, amount, '1'), throwsFormatException);
      }
      for (final price in [
        '',
        '0.001',
        '-2',
        '1.',
        '01',
        '90071992547409.92',
      ]) {
        expect(() => OrderLine(stock, '0.001', price), throwsFormatException);
      }
      for (final lines in [
        <OrderLine>[],
        [line, line],
        [line, another],
        List.filled(101, line),
      ]) {
        expect(() => OrderRequest.purchase(lines), throwsFormatException);
      }
      expect(
        () => OrderRequest.purchase([line], supplier: wrong),
        throwsFormatException,
      );
    },
  );
  test(
    'order, receipt and reversal are separate and each retries its own key',
    () async {
      final purchase = OrderRequest.purchase([
        OrderLine(await item(), '2', '7.5'),
      ]);
      final receipt = purchase.receipt();
      final reversal = receipt.reversal();
      expect({purchase.id, receipt.id, reversal.id}, hasLength(3));
      expect(receipt.path, '/shops/$shop/receipts-of-stock');
      expect(receipt.data, {
        'purchase_id': purchase.id,
        'request_id': receipt.id,
      });
      expect(reversal.path, '/shops/$shop/receipt-reversals');
      expect(reversal.data, {
        'receipt_id': receipt.id,
        'request_id': reversal.id,
      });
      expect(() => purchase.reversal(), throwsStateError);
      expect(() => receipt.receipt(), throwsStateError);
      final tokens = AndroidTokens('a' * 43, 'b' * 43);
      final csrf = 'c' * 32;
      for (final native in [true, false]) {
        for (final op in [purchase, receipt, reversal]) {
          int posts = 0;
          final client = MockClient((r) async {
            if (r.url.path == '/auth/csrf')
              return http.Response(
                '',
                204,
                headers: {'set-cookie': 'csrftoken=$csrf; Secure; Path=/'},
              );
            expect(r.method, 'POST');
            expect(r.headers['x-csrftoken'], csrf);
            expect(
              r.headers['authorization'],
              native ? 'Bearer ${tokens.access}' : null,
            );
            expect(r.followRedirects, isFalse);
            expect(r.url.path, op.path);
            expect(jsonDecode(r.body), op.data);
            return json({'id': ++posts == 1 ? other : op.id}, 201);
          });
          final android = AndroidAuthApi(origin, client);
          final browser = BrowserAuthApi(
            origin,
            client,
            () => 'csrftoken=$csrf',
          );
          Future<void> send() => native
              ? android.order(tokens, op, active: () => true)
              : browser.order(op);
          await expectLater(send(), throwsA(isA<AuthFailure>()));
          await send();
          expect(posts, 2);
        }
      }
    },
  );
}
