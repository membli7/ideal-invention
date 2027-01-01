import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/features/sales/receipt.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const id = '12345678-1234-4234-9234-123456789abc';
  const line = {
    'product_id': shop,
    'name_en': 'Tea',
    'name_sw': 'Chai',
    'unit': 'kg',
    'unit_price_cents': '101',
    'quantity_thousandths': '500',
    'discount_cents': '1',
    'revenue_cents': '50',
  };
  const data = {
    'id': id,
    'kind': 'items',
    'sold_at': '2026-12-30T23:01:02.123456+00:00',
    'cash_cents': '10',
    'mpesa_cents': '40',
    'total_cents': '50',
    'lines': [line],
  };
  Future<SaleReceipt> read(Object body) => ReceiptQuery(shop, id).read(
    MockClient((r) async {
      expect(r.method, 'GET');
      expect(r.url.path, '/shops/$shop/sales/receipts/$id');
      expect(r.followRedirects, isFalse);
      expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
      return http.Response(
        jsonEncode(body),
        200,
        headers: {'content-type': 'application/json'},
      );
    }),
    Uri.https('shop.example.test'),
    access: 'a' * 43,
  );

  test(
    'item credit requires lines, positive unpaid share and exact totals',
    () async {
      final mixed = {
        ...data,
        'kind': 'item_credit',
        'cash_cents': '9',
        'credit_cents': '1',
      };
      final parsed = await read(mixed);
      expect(parsed.credit, BigInt.one);
      expect(parsed.lines!.single.revenue, BigInt.from(50));
      final full = await read({
        ...mixed,
        'cash_cents': '0',
        'mpesa_cents': '0',
        'credit_cents': '50',
      });
      expect(full.credit, full.total);
      for (final bad in [
        {...data, 'kind': 'item_credit'},
        {...data, 'kind': 'item_credit', 'credit_cents': '0'},
        {...mixed, 'credit_cents': '2'},
        {...mixed, 'total_cents': '51', 'credit_cents': '2'},
        {...mixed, 'customer_id': shop},
        {...mixed, 'lines': null},
        {...mixed, 'lines': []},
        {
          ...mixed,
          'lines': [line, line],
          'total_cents': '100',
          'credit_cents': '51',
        },
      ]) {
        await expectLater(read(bad), throwsA(isA<AuthFailure>()));
      }
    },
  );

  test(
    'credit receipt requires exact tender and a positive original credit share',
    () async {
      final credit = <String, Object?>{
        ...data,
        'kind': 'amount',
        'lines': [],
        'credit_cents': '5',
        'total_cents': '55',
      };
      expect((await read(credit)).lines, isEmpty);
      final limit = {
        ...credit,
        'cash_cents': '0',
        'mpesa_cents': '0',
        'credit_cents': '9223372036854775807',
        'total_cents': '9223372036854775807',
      };
      expect((await read(limit)).cash, BigInt.zero);
      for (final bad in [
        {...credit, 'total_cents': '50'},
        {...credit, 'credit_cents': '0', 'total_cents': '50'},
        {...credit, 'credit_cents': null},
        {...credit, 'credit_cents': 5},
        {...credit, 'credit_cents': '05'},
        {...credit, 'customer_id': id},
        {...credit, 'credit_cents': '-1', 'total_cents': '49'},
        {...limit, 'total_cents': '9223372036854775808', 'cash_cents': '1'},
        {...data, 'credit_cents': '1', 'cash_cents': '9'},
        {...data, 'credit_cents': '1', 'cash_cents': '9', 'lines': null},
      ]) {
        await expectLater(read(bad), throwsA(isA<AuthFailure>()));
      }
    },
  );
  test(
    'preserve original lines and distinguish historical from amount sales',
    () async {
      final sale = await read(data);
      expect(sale.lines!.single.nameSw, 'Chai');
      expect(sale.lines!.single.thousandths, 500);
      expect(sale.lines!.single.revenue, BigInt.from(50));
      expect(sale.soldAt.isUtc, isTrue);
      expect((await read({...data, 'lines': null})).lines, isNull);
      expect(
        (await read({...data, 'kind': 'amount', 'lines': []})).lines,
        isEmpty,
      );
    },
  );
  test('reject stale identity, invalid dates, extra costs, duplicate lines and wrong totals', () async {
    for (final bad in [
      {...data, 'id': shop},
      {...data, 'kind': 'amount'},
      {...data, 'cost_cents': '1'},
      {...data, 'sold_at': '2026-02-30T23:01:02+00:00'},
      {...data, 'cash_cents': '0'},
      {...data, 'lines': []},
      {
        ...data,
        'lines': [line, line],
        'total_cents': '100',
        'cash_cents': '60',
      },
      for (final fields in [
        {'unit_price_cents': '99'},
        {'name_en': 'a\nb'},
        {'revenue_cents': '49'},
        {'cost_cents': '1'},
      ])
        {
          ...data,
          'lines': [
            {...line, ...fields},
          ],
        },
    ]) {
      await expectLater(read(bad), throwsA(isA<AuthFailure>()));
    }
  });
}
