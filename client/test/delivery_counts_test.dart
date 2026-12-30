import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/login_challenge.dart';
import 'package:ideal_invention/features/purchases/deliveries.dart';
import 'package:ideal_invention/features/purchases/delivery_counts.dart';
import 'package:ideal_invention/features/purchases/stock_page.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const first = '22345678-1234-4234-8234-123456789abc';
  const second = '32345678-1234-4234-8234-123456789abc';
  const assignment = '42345678-1234-4234-8234-123456789abc';
  final origin = Uri.https('shop.example.test');
  http.Response json(Object data) => http.Response.bytes(
    utf8.encode(jsonEncode(data)),
    200,
    headers: {'content-type': 'application/json'},
  );
  late Delivery delivery;
  setUp(() async {
    final client = MockClient(
      (r) async => json({
        'deliveries': [
          {
            'id': assignment,
            'confirmed_by_me': false,
            'items': [
              for (final id in [second, first])
                {
                  'product_id': id,
                  'unit': 'kg',
                  'quantity_thousandths': id == first ? '1000' : '125',
                },
            ],
          },
        ],
        'next': null,
      }),
    );
    delivery = (await const DeliveryQuery(
      shop,
    ).read(client, origin)).deliveries.single;
  });
  Future<StockPage> page(
    List<String> ids, {
    String? next,
    String unit = 'kg',
    String store = shop,
    bool owner = false,
  }) {
    final client = MockClient(
      (r) async => json({
        'stock': [
          for (final id in ids)
            {
              'id': id,
              'name_en': id == first ? 'Tea' : 'Rice',
              'name_sw': id == first ? 'Chai' : 'Mchele',
              'unit': unit,
              'quantity_thousandths': '0',
              'negative': false,
              'sell_price_cents': '100',
              if (owner) ...{
                'sequence': '0',
                'reorder_thousandths': '0',
                'value_cents': '0',
              },
            },
        ],
        'next': next,
      }),
    );
    return StockQuery(store, owner: owner).read(client, origin);
  }

  test(
    'resolve only assigned items across attendant pages in delivery order',
    () async {
      final cursors = <String?>[];
      final counts = await DeliveryCounts.resolve(delivery, (q) {
        expect(q.shopId, shop);
        expect(q.owner, isFalse);
        expect(q.low, isFalse);
        cursors.add(q.cursor);
        return q.cursor == null
            ? page([shop, first], next: 'more')
            : page([second], next: 'unused');
      });
      expect(cursors, [null, 'more']);
      expect(counts.lines.map((l) => l.nameEn), ['Rice', 'Tea']);
      expect(counts.lines.map((l) => l.nameSw), ['Mchele', 'Chai']);
      expect(counts.lines.first.unit, 'kg');
      expect(() => counts.lines.clear(), throwsUnsupportedError);
      for (final raw in [
        '',
        '0',
        '0.1250',
        '1.25e-1',
        '0.124',
        '00.125',
        '0.126',
        ' 0.125',
      ]) {
        expect(() => counts.review([raw, '1']), throwsFormatException);
      }
      expect(() => counts.review(['0.125']), throwsFormatException);
      final receipt = counts.review(['0.125', '1.00']);
      expect(receipt.data['assignment_id'], assignment);
      expect(receipt.data['quantities'], {first: '1000', second: '125'});
    },
  );
  test('missing product, unit change, owner projection and wrong shop block review', () async {
    for (final invalid in [
      page([first]),
      page([first, second], unit: 'bag'),
      page([first, second], owner: true),
      page([first, second], store: second),
    ]) {
      await expectLater(
        DeliveryCounts.resolve(delivery, (_) => invalid),
        throwsA(isA<AuthFailure>()),
      );
    }
  });
  test(
    'revocation, duplicate item or looping cursor abandons partial results',
    () async {
      for (final mode in ['duplicate', 'revoked', 'loop']) {
        int n = 0;
        await expectLater(
          DeliveryCounts.resolve(delivery, (q) async {
            if (++n == 1) return page([first], next: 'a');
            if (mode == 'revoked') throw const AuthFailure(403);
            if (mode == 'duplicate') return page([first, second]);
            if (n > 3) fail('cursor loop');
            return page([shop], next: n == 2 ? 'b' : 'a');
          }),
          throwsA(
            isA<AuthFailure>().having(
              (e) => e.status,
              'status',
              mode == 'revoked' ? 403 : null,
            ),
          ),
        );
      }
    },
  );
}
