import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show MethodChannel;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/main.dart';
import 'package:material_ui/material_ui.dart';

import 'support/csv.dart';
import 'support/jpeg.dart';
import 'support/products.dart';
import 'support/purchases.dart';

void main() {
  const current = {
    'id': '12345678-1234-4123-9123-123456789abc',
    'created_at': '2026-12-24T21:05:00Z',
    'current': true,
  };
  const other = {
    'id': '22345678-1234-4123-a123-123456789abc',
    'created_at': '2026-12-24T21:12:00Z',
    'current': false,
  };
  final posted = <String>[];
  final phone = '07' + '0' * 8;
  final code = '1' * 6;
  bool signedIn = false,
      hasOther = true,
      lost = false,
      unavailable = false,
      denyLogout = false;
  Completer<void>? pending;
  bool denyRevoke = false;
  bool changedDevice = false;
  int reads = 0;
  late Future<http.Response> Function(http.Request) shops;
  http.Response page([String? name, String? next]) => http.Response.bytes(
    utf8.encode(
      jsonEncode({
        'shops': [
          if (name != null) {'id': current['id'], 'name': name},
        ],
        'next': next,
      }),
    ),
    200,
    headers: {'content-type': 'application/json'},
  );

  setUp(() {
    posted.clear();
    shops = (_) async => fail('unexpected shop request');
    changedDevice = false;
    denyRevoke = false;
    reads = 0;
    signedIn = lost = unavailable = denyLogout = false;
    hasOther = true;
    pending = null;
  });
  BrowserAuthApi create() => BrowserAuthApi(
    Uri.parse('https://shop.example.test'),
    MockClient((r) async {
      final path = r.url.path;
      if (path.startsWith('/shops/${current["id"]}/sales/receipts/'))
        return shops(r);
      if (path ==
          '/shops/${current["id"]}/products/12345678-1234-4234-8234-123456789abc/photo')
        return shops(r);
      if (path.startsWith('/shops/${current["id"]}/products/import/'))
        return shops(r);
      if (path == '/shops/${other["id"]}/products' ||
          path == '/shops' ||
          path == '/shops/${current["id"]}/purchase-history' ||
          path == '/shops/${current["id"]}/sales/items' ||
          path == '/shops/${current["id"]}/sales/returns' ||
          path == '/shops/${current["id"]}/sales/amount' ||
          path == '/shops/${current["id"]}/opening-balances' ||
          path == '/shops/${current["id"]}/opening-reversals' ||
          path == '/shops/${current["id"]}/stock' ||
          path == '/shops/${current["id"]}/deliveries' ||
          path == '/shops/${current["id"]}/memberships' ||
          path == '/shops/${current["id"]}/delivery-assignments' ||
          path == '/shops/${current["id"]}/customers' ||
          path == '/shops/${current["id"]}/suppliers' ||
          path == '/shops/${current["id"]}/purchases' ||
          path == '/shops/${current["id"]}/receipts-of-stock' ||
          path == '/shops/${current["id"]}/receipt-reversals' ||
          path == '/shops/${current["id"]}/adjustments' ||
          path == '/shops/${current["id"]}/products' ||
          path ==
              '/shops/${current["id"]}/products/12345678-1234-4234-8234-123456789abc/edit')
        return shops(r);
      if (path == '/auth/csrf') return http.Response('', 204);
      if (path == '/auth/devices') {
        reads++;
        await pending?.future;
        if (unavailable) return http.Response('untrusted', 503);
        if (!signedIn) return http.Response('', 401);
        return http.Response(
          jsonEncode({
            'devices': changedDevice
                ? [
                    {...other, 'current': true},
                  ]
                : [current, if (hasOther) other],
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      }
      posted.add(path);
      if (path == '/auth/otp/request') return http.Response('', 202);
      if (path == '/auth/otp/verify') {
        if (jsonDecode(r.body)['code'] != code)
          return http.Response('untrusted', 401);
        signedIn = true;
        if (lost) throw http.ClientException('untrusted');
        return http.Response('', 204);
      }
      if (path == '/auth/devices/${other["id"]}/revoke') {
        if (denyRevoke) return http.Response('', 503);
        hasOther = false;
        return http.Response('', 204);
      }
      if (path == '/auth/logout') {
        if (denyLogout) return http.Response('untrusted', 503);
        signedIn = false;
        return http.Response('', 204);
      }
      fail('unexpected request');
    }),
    () => 'csrftoken=${"a" * 32}',
  );
  Future<void> settle(WidgetTester t) async {
    // Web streams can schedule work outside the test clock. Give the browser
    // event loop a turn before pumpAndSettle advances the request timeout.
    if (kIsWeb) {
      for (var i = 0; i < 10; i++) {
        await t.pump();
        await t.runAsync(() => Future<void>.delayed(Duration.zero));
      }
    }
    await t.pumpAndSettle();
  }

  Future<void> start(WidgetTester t, [bool sw = false]) async {
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpWidget(
      ShopApp(locale: Locale(sw ? 'sw' : 'en'), browserFactory: create),
    );
    await settle(t);
  }

  Future<void> tap(WidgetTester t, String title) async {
    final target = find.text(title);
    await t.ensureVisible(target);
    await t.pump();
    await t.tap(target);
    await settle(t);
  }

  Future<void> submit(WidgetTester t, String value) async {
    await t.enterText(find.byType(TextField), value);
    await t.pump();
    await t.tap(find.byType(FilledButton));
    await t.pumpAndSettle();
  }

  for (final sw in [false, true]) {
    for (final mode in ['success', 'conflict', 'revoked']) {
      testWidgets('attendant delivery $mode sw=$sw', (t) async {
        signedIn = true;
        final writes = <String>[];
        var history = false;
        int stockReads = 0;
        const product = '12345678-1234-4234-8234-123456789def';
        http.Response reply(Object value, [int status = 200]) =>
            http.Response.bytes(
              utf8.encode(jsonEncode(value)),
              status,
              headers: {'content-type': 'application/json'},
            );
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products') return productList(owner: false);
          if (path == 'stock') {
            if (++stockReads > 1 && mode == 'revoked')
              return http.Response('', 403);
            return reply({
              'stock': [
                {
                  'id': product,
                  'name_en': 'Tea',
                  'name_sw': 'Chai',
                  'unit': 'kg',
                  'quantity_thousandths': '0',
                  'negative': false,
                  'sell_price_cents': '100',
                },
              ],
              'next': null,
            });
          }
          if (path == 'deliveries') {
            final next = r.url.queryParameters['cursor'];
            return reply({
              'deliveries': [
                {
                  'id': next == null ? other['id'] : current['id'],
                  'confirmed_by_me': next == null || history,
                  'items': [
                    {
                      'product_id': product,
                      'unit': 'kg',
                      'quantity_thousandths': '1250',
                    },
                  ],
                },
              ],
              'next': next == null ? 'more' : null,
            });
          }
          expect(path, 'receipts-of-stock');
          writes.add(r.body);
          if (mode == 'conflict') return http.Response('', 409);
          if (writes.length == 1) throw http.ClientException('lost');
          history = true;
          return reply({'id': jsonDecode(r.body)['request_id']}, 201);
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
        final title = sw ? 'Mizigo yangu' : 'My deliveries';
        final check = sw ? 'Hesabu bidhaa' : 'Count items';
        final done = sw ? 'Ulishathibitisha' : 'Confirmed by you';
        final confirm = sw ? 'Thibitisha' : 'Confirm';
        final review = sw ? 'Kagua' : 'Review';
        await tap(t, title);
        expect(find.text(done), findsOneWidget);
        expect(find.text(check), findsNothing);
        await tap(t, sw ? 'Ukurasa unaofuata' : 'Next page');
        await tap(t, check);
        if (mode == 'revoked') {
          expect(find.text(title), findsNothing);
          expect(find.byType(TextField), findsNothing);
          expect(writes, isEmpty);
          return;
        }
        expect(find.text(sw ? 'Chai' : 'Tea'), findsOneWidget);
        expect(find.textContaining('KES'), findsNothing);
        await t.enterText(find.byType(TextField), '1.249');
        await tap(t, review);
        expect(find.text(confirm), findsNothing);
        await t.enterText(find.byType(TextField), '1.25');
        await tap(t, review);
        expect(writes, isEmpty);
        expect(find.text('1.250 kg'), findsOneWidget);
        expect(find.text(current['id']! as String), findsOneWidget);
        await tap(t, confirm);
        expect(writes, hasLength(1));
        expect(jsonDecode(writes.first)['quantities'], {product: '1250'});
        expect(find.byType(TextField), findsNothing);
        if (mode == 'success') {
          await tap(t, sw ? 'Jaribu tena' : 'Try again');
          expect(writes, hasLength(2));
          expect(writes.first, writes.last);
          expect(find.text(done), findsOneWidget);
          expect(find.text(check), findsNothing);
        } else {
          expect(find.text(confirm), findsNothing);
          expect(find.text(sw ? 'Jaribu tena' : 'Try again'), findsNothing);
          await tap(t, sw ? 'Rudi kwenye bidhaa' : 'Back to stock');
          expect(stockReads, 3);
        }
        expect(t.takeException(), isNull);
      });
    }
    testWidgets('owner assigns delivery to an active attendant sw=$sw', (
      t,
    ) async {
      signedIn = true;
      final writes = <String>[];
      const recipient = '32345678-1234-4234-8234-123456789abc';
      const inactive = '42345678-1234-4234-8234-123456789abc';
      String? purchase;
      http.Response reply(Object value, [int status = 200]) =>
          http.Response.bytes(
            utf8.encode(jsonEncode(value)),
            status,
            headers: {'content-type': 'application/json'},
          );
      shops = (r) async {
        final path = r.url.pathSegments.last;
        if (path == 'shops') return page('Demo');
        if (path == 'products') return productList(owner: true, hint: '1');
        if (path == 'stock')
          return reply({
            'stock': [
              {
                'id': other['id'],
                'name_en': 'Tea',
                'name_sw': 'Chai',
                'unit': 'kg',
                'quantity_thousandths': '0',
                'negative': false,
                'sell_price_cents': '100',
                'sequence': '0',
                'value_cents': '0',
                'reorder_thousandths': '0',
              },
            ],
            'next': null,
          });
        if (path == 'memberships') {
          final more = r.url.queryParameters['cursor'] == 'more';
          return reply({
            'memberships': [
              {
                'id': other['id'],
                'user_id': more ? recipient : inactive,
                'role': 'attendant',
                'active': more,
              },
            ],
            'next': more ? null : 'more',
          });
        }
        if (path == 'purchases') {
          purchase = jsonDecode(r.body)['request_id'] as String;
          return reply({'id': purchase}, 201);
        }
        expect(path, 'delivery-assignments');
        writes.add(r.body);
        if (writes.length == 1) throw http.ClientException('lost');
        return reply({'id': jsonDecode(r.body)['request_id']}, 201);
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
      await tap(t, sw ? 'Ununuzi mpya' : 'New purchase');
      await tap(t, sw ? 'Ongeza bidhaa nyingine' : 'Add item');
      await tap(t, sw ? 'Chai' : 'Tea');
      await t.enterText(find.byType(TextField).first, '1.25');
      await t.enterText(find.byType(TextField).last, '5');
      await tap(t, sw ? 'Ongeza' : 'Add');
      await tap(t, sw ? 'Kagua' : 'Review');
      final assign = sw ? 'Mkabidhi mhudumu' : 'Assign to attendant';
      final confirm = sw ? 'Thibitisha' : 'Confirm';
      expect(find.text(assign), findsNothing);
      await tap(t, confirm);
      await tap(t, assign);
      expect(find.text(inactive), findsNothing);
      await tap(t, sw ? 'Ukurasa unaofuata' : 'Next page');
      await tap(t, recipient);
      expect(find.textContaining('KES'), findsNothing);
      expect(writes, isEmpty);
      await tap(t, confirm);
      expect(writes, hasLength(1));
      expect(find.text(confirm), findsNothing);
      await tap(t, sw ? 'Jaribu tena' : 'Try again');
      expect(writes, hasLength(2));
      expect(writes.first, writes.last);
      final write = jsonDecode(writes.first);
      expect(write['purchase_id'], purchase);
      expect(write['recipient_id'], other['id']);
      expect(find.text(write['request_id'] as String), findsOneWidget);
      expect(find.text(assign), findsNothing);
      await tap(t, sw ? 'Rudi kwenye bidhaa' : 'Back to stock');
      expect(t.takeException(), isNull);
    });
    for (final state in ['open', 'received', 'reversed', 'revoked', 'paging']) {
      testWidgets('purchase history $state sw=$sw', (t) async {
        signedIn = true;
        final posts = <String>[];
        final cursors = <String?>[];
        final history = sw ? 'Ununuzi uliopita' : 'Purchase history';
        final receive = sw ? 'Pokea bidhaa' : 'Receive goods';
        final reverse = sw ? 'Tengua upokeaji' : 'Reverse receipt';
        final assign = sw ? 'Mkabidhi mhudumu' : 'Assign to attendant';
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products') return productList(owner: true, hint: '1');
          if (path == 'stock')
            return purchaseReply({'stock': [], 'next': null});
          if (path == 'purchase-history') {
            expect(r.method, 'GET');
            if (state == 'revoked') return http.Response('', 403);
            cursors.add(r.url.queryParameters['cursor']);
            if (state == 'paging') {
              if (cursors.length == 1)
                return historyReply(state, next: 'page:2');
              if (cursors.length == 2) throw http.ClientException('offline');
              if (cursors.length == 3) return http.Response('', 400);
              if (cursors.length == 4) return historyReply('empty');
            }
            return historyReply(state);
          }
          expect(
            path,
            state == 'open' ? 'receipts-of-stock' : 'receipt-reversals',
          );
          expect(r.method, 'POST');
          posts.add(r.body);
          if (posts.length == 1) throw http.ClientException('lost');
          return http.Response(
            jsonEncode({'id': jsonDecode(r.body)['request_id']}),
            201,
            headers: {'content-type': 'application/json'},
          );
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
        await tap(t, history);
        if (state == 'revoked') {
          expect(find.text(history), findsNothing);
          expect(find.textContaining('KES'), findsNothing);
          return;
        }
        expect(find.textContaining('00:10:00'), findsOneWidget);
        if (state == 'paging') {
          await tap(t, sw ? 'Ukurasa unaofuata' : 'Next page');
          expect(find.text('Tea farm'), findsNothing);
          expect(find.textContaining('KES'), findsNothing);
          expect(
            find.text(sw ? 'Hakuna muunganisho.' : 'No connection.'),
            findsOneWidget,
          );
          await tap(t, sw ? 'Jaribu tena' : 'Try again');
          expect(
            find.text(
              sw
                  ? 'Imeshindikana kupakia ununuzi.'
                  : 'Could not load purchases.',
            ),
            findsOneWidget,
          );
          await tap(t, sw ? 'Ukurasa wa kwanza' : 'First page');
          expect(
            find.text(
              sw ? 'Hakuna ununuzi uliopatikana.' : 'No purchases found.',
            ),
            findsOneWidget,
          );
          await tap(t, sw ? 'Onyesha ununuzi upya' : 'Refresh purchases');
          expect(cursors, [null, 'page:2', 'page:2', null, null]);
        }
        await tap(t, 'Tea farm');
        expect(find.text(sw ? 'Chai' : 'Tea'), findsOneWidget);
        expect(find.text('1.250 kg'), findsOneWidget);
        expect(
          find.text(receive),
          state == 'open' || state == 'paging' ? findsOneWidget : findsNothing,
        );
        expect(
          find.text(assign),
          state == 'open' ? findsOneWidget : findsNothing,
        );
        expect(
          find.text(reverse),
          state == 'received' ? findsOneWidget : findsNothing,
        );
        expect(posts, isEmpty);
        if (state == 'paging') expect(find.text(assignmentId), findsOneWidget);
        if (state == 'open' || state == 'received') {
          await tap(t, state == 'open' ? receive : reverse);
          expect(posts, isEmpty);
          await tap(t, sw ? 'Thibitisha' : 'Confirm');
          expect(posts, hasLength(1));
          await tap(t, sw ? 'Jaribu tena' : 'Try again');
          expect(posts, hasLength(2));
          expect(posts.first, posts.last);
          final data = jsonDecode(posts.first);
          expect(
            data[state == 'open' ? 'purchase_id' : 'receipt_id'],
            state == 'open' ? purchaseId : receiptId,
          );
        }
        expect(t.takeException(), isNull);
      });
    }
    testWidgets('purchase review, receipt and reversal sw=$sw', (t) async {
      signedIn = true;
      Future<void> action(String label) async {
        await t.scrollUntilVisible(
          find.text(label),
          180,
          scrollable: find.byType(Scrollable).first,
        );
        await tap(t, label);
      }

      final posts = <String>[];
      final paths = <String>[];
      http.Response reply(Object value, [int status = 200]) =>
          http.Response.bytes(
            utf8.encode(jsonEncode(value)),
            status,
            headers: {'content-type': 'application/json'},
          );
      shops = (r) async {
        final path = r.url.pathSegments.last;
        if (path == 'shops') return page('Demo');
        if (path == 'products') return productList(owner: true, hint: '1');
        if (path == 'suppliers')
          return reply({
            'suppliers': [
              {'id': other['id'], 'name': 'Kahawa'},
            ],
            'next': null,
          });
        if (path == 'stock')
          return reply({
            'stock': [
              for (final product in [current, other])
                {
                  'id': product['id'],
                  'name_en': product == current ? 'Tea' : 'Rice',
                  'name_sw': product == current ? 'Chai' : 'Mchele',
                  'unit': 'kg',
                  'sell_price_cents': '150',
                  'quantity_thousandths': '1250',
                  'negative': false,
                  'sequence': '1',
                  'value_cents': '200',
                  'reorder_thousandths': '0',
                },
            ],
            'next': null,
          });
        expect(r.method, 'POST');
        paths.add(path);
        posts.add(r.body);
        if (posts.length.isOdd) throw http.ClientException('lost');
        return reply({'id': jsonDecode(r.body)['request_id']}, 201);
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
      await tap(t, sw ? 'Ununuzi mpya' : 'New purchase');
      await tap(t, sw ? 'Chagua msambazaji' : 'Choose supplier');
      await tap(t, 'Kahawa');
      for (final first in [true, false]) {
        await tap(t, sw ? 'Ongeza bidhaa nyingine' : 'Add item');
        await tap(t, first ? (sw ? 'Chai' : 'Tea') : (sw ? 'Mchele' : 'Rice'));
        await t.enterText(find.byType(TextField).first, first ? '1.555' : '2');
        if (first) {
          await t.enterText(find.byType(TextField).last, '1.321');
          await tap(t, sw ? 'Ongeza' : 'Add');
          expect(find.byType(TextField), findsNWidgets(2));
        }
        await t.enterText(find.byType(TextField).last, first ? '1.32' : '3');
        await tap(t, sw ? 'Ongeza' : 'Add');
      }
      await action(sw ? 'Kagua' : 'Review');
      expect(find.text('KES 4.32'), findsOneWidget);
      expect(posts, isEmpty);
      for (final path in [
        'purchases',
        'receipts-of-stock',
        'receipt-reversals',
      ]) {
        if (path == 'receipts-of-stock')
          await action(sw ? 'Pokea bidhaa' : 'Receive goods');
        if (path == 'receipt-reversals')
          await action(sw ? 'Tengua upokeaji' : 'Reverse receipt');
        expect(posts.length.isEven, isTrue);
        await action(sw ? 'Thibitisha' : 'Confirm');
        expect(paths.last, path);
        expect(posts.length.isOdd, isTrue);
        await action(sw ? 'Jaribu tena' : 'Try again');
        expect(posts[posts.length - 2], posts.last);
      }
      expect(posts, hasLength(6));
      final purchase = jsonDecode(posts.first);
      expect(purchase['supplier_id'], other['id']);
      expect(purchase['lines'][0]['quantity_thousandths'], '1555');
      expect(jsonDecode(posts[2])['purchase_id'], purchase['request_id']);
      expect(
        jsonDecode(posts[4])['receipt_id'],
        jsonDecode(posts[2])['request_id'],
      );
      await action(sw ? 'Rudi kwenye bidhaa' : 'Back to stock');
      expect(find.text(sw ? 'Ununuzi mpya' : 'New purchase'), findsOneWidget);
      expect(t.takeException(), isNull);
    });
    testWidgets('repeated item tap increases a single discounted line sw=$sw', (
      t,
    ) async {
      signedIn = true;
      final writes = <Map<String, dynamic>>[];
      shops = (r) async {
        final path = r.url.pathSegments.last;
        if (path == 'shops') return page('Demo');
        if (path == 'products') return productList(owner: true, hint: '1');
        expect(path, 'items');
        writes.add(jsonDecode(r.body) as Map<String, dynamic>);
        return http.Response(
          jsonEncode({'id': writes.last['request_id']}),
          201,
          headers: {'content-type': 'application/json'},
        );
      };
      await start(t, sw);
      final milk = sw ? 'Maziwa' : 'Milk';
      for (final label in [
        sw ? 'Maduka' : 'Shops',
        'Demo',
        sw ? 'Mauzo ya haraka' : 'Quick sale',
        sw ? 'Chagua bidhaa' : 'Choose items',
        milk,
      ]) {
        await tap(t, label);
      }
      await t.enterText(find.byType(TextField).first, '0.5');
      await t.enterText(find.byType(TextField).last, '0.05');
      await tap(t, sw ? 'Ongeza' : 'Add');
      await tap(t, milk);
      expect(find.textContaining('1.500 L'), findsOneWidget);
      await tap(t, sw ? 'Malipo' : 'Checkout');
      await tap(t, sw ? 'Hifadhi mauzo' : 'Record sale');
      expect(writes.single['cash_cents'], '6880');
      expect(writes.single['lines'], [
        {
          'product_id': '12345678-1234-4234-8234-123456789abc',
          'unit': 'L',
          'quantity_thousandths': '1500',
          'discount_cents': '5',
        },
      ]);
    });
    testWidgets('quick amount sale double tap and rejection sw=$sw', (t) async {
      signedIn = true;
      final pendingSale = Completer<void>();
      final ids = <String>[];
      shops = (r) async {
        final path = r.url.pathSegments.last;
        if (path == 'shops') return page('Demo');
        if (path == 'products') return productList(owner: false);
        expect(path, 'amount');
        ids.add(jsonDecode(r.body)['request_id'] as String);
        await pendingSale.future;
        return http.Response('', ids.length == 1 ? 400 : 404);
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      await tap(t, sw ? 'Mauzo ya haraka' : 'Quick sale');
      await t.enterText(find.byType(TextField), '5');
      await settle(t);
      final save = sw ? 'Hifadhi mauzo' : 'Record sale';
      await t.tap(find.text(save));
      await t.tap(find.text(save));
      await t.pump();
      pendingSale.complete();
      await settle(t);
      expect(ids, hasLength(1));
      expect(find.text(sw ? 'Jaribu tena' : 'Try again'), findsNothing);
      expect(find.byType(TextField), findsOneWidget);
      await t.enterText(find.byType(TextField), '3');
      await settle(t);
      await tap(t, save);
      expect(ids, hasLength(2));
      expect(ids.first, isNot(ids.last));
      expect(find.text(save), findsNothing);
      expect(find.text(ids.last), findsNothing);
    });
    testWidgets('credit receipt shows only the original unpaid share sw=$sw', (
      t,
    ) async {
      signedIn = true;
      const id = 'a9123456-1234-4234-8234-123456789abc';
      shops = (r) async {
        if (r.url.path == '/shops') return page('Demo');
        if (r.url.path.endsWith('/products'))
          return productList(owner: true, hint: '1');
        expect(r.method, 'GET');
        expect(r.url.path, '/shops/${current["id"]}/sales/receipts/$id');
        return http.Response(
          jsonEncode({
            'id': id,
            'kind': 'amount',
            'lines': [],
            'sold_at': '2026-12-31T20:59:00+00:00',
            'cash_cents': '100',
            'mpesa_cents': '200',
            'credit_cents': '350',
            'total_cents': '650',
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      };
      await start(t, sw);
      for (final label in [
        sw ? 'Maduka' : 'Shops',
        'Demo',
        sw ? 'Mauzo ya haraka' : 'Quick sale',
        sw ? 'Tafuta risiti' : 'Find receipt',
      ]) {
        await tap(t, label);
      }
      await t.enterText(find.byType(TextField), id);
      await tap(t, sw ? 'Angalia risiti' : 'View receipt');
      expect(find.text('KES 6.50'), findsOneWidget);
      expect(
        find.text(sw ? 'Pesa taslimu · KES 1.00' : 'Cash · KES 1.00'),
        findsOneWidget,
      );
      expect(find.text('M-Pesa · KES 2.00'), findsOneWidget);
      expect(
        find.text(
          sw ? 'Deni wakati wa mauzo · KES 3.50' : 'Unpaid at sale · KES 3.50',
        ),
        findsOneWidget,
      );
      expect(find.text(sw ? 'Rudisha bidhaa' : 'Return item'), findsNothing);
    });
    testWidgets('credit receipt previews debt separately sw=$sw', (t) async {
      signedIn = true;
      const id = 'a9123456-1234-4234-8234-123456789abc';
      final writes = <String>[];
      var reads = 0;
      shops = (r) async {
        if (r.url.path.endsWith('/sales/returns')) {
          expect(r.method, 'POST');
          writes.add(r.body);
          if (writes.length == 1) return http.Response('', 503);
          return http.Response(
            jsonEncode({'id': jsonDecode(r.body)['request_id']}),
            201,
            headers: {'content-type': 'application/json'},
          );
        }
        if (r.url.path.contains('/return-preview/')) {
          reads++;
          expect(r.method, 'GET');
          expect(
            r.url.path,
            '/shops/${current["id"]}/sales/receipts/$id/return-preview/${current["id"]}',
          );
          expect(r.url.queryParameters, {'quantity_thousandths': '1000'});
          return http.Response(
            jsonEncode({
              'sale_id': id,
              'product_id': current['id'],
              'quantity_thousandths': '1000',
              'debt_reduction_cents': '350',
              'refund_cents': '300',
              'cash_limit_cents': '100',
              'mpesa_limit_cents': '200',
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        if (r.url.path == '/shops') return page('Demo');
        if (r.url.path.endsWith('/products'))
          return productList(owner: true, hint: '1');
        expect(r.method, 'GET');
        expect(r.url.path, '/shops/${current["id"]}/sales/receipts/$id');
        return http.Response(
          jsonEncode({
            'id': id,
            'kind': 'item_credit',
            'lines': [
              {
                'product_id': current['id'],
                'name_en': 'Tea',
                'name_sw': 'Chai',
                'unit': 'kg',
                'unit_price_cents': '700',
                'quantity_thousandths': '1000',
                'discount_cents': '50',
                'revenue_cents': '650',
              },
            ],
            'sold_at': '2026-12-31T20:59:00+00:00',
            'cash_cents': '100',
            'mpesa_cents': '200',
            'credit_cents': '350',
            'total_cents': '650',
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      };
      await start(t, sw);
      for (final label in [
        sw ? 'Maduka' : 'Shops',
        'Demo',
        sw ? 'Mauzo ya haraka' : 'Quick sale',
        sw ? 'Tafuta risiti' : 'Find receipt',
      ]) {
        await tap(t, label);
      }
      await t.enterText(find.byType(TextField), id);
      await tap(t, sw ? 'Angalia risiti' : 'View receipt');
      expect(find.text('KES 6.50'), findsNWidgets(2));
      expect(find.text(sw ? 'Chai' : 'Tea'), findsOneWidget);
      expect(
        find.text(sw ? 'Pesa taslimu · KES 1.00' : 'Cash · KES 1.00'),
        findsOneWidget,
      );
      expect(find.text('M-Pesa · KES 2.00'), findsOneWidget);
      expect(
        find.text(
          sw ? 'Deni wakati wa mauzo · KES 3.50' : 'Unpaid at sale · KES 3.50',
        ),
        findsOneWidget,
      );
      expect(find.text(sw ? 'Rudisha bidhaa' : 'Return item'), findsNothing);
      await tap(t, sw ? 'Rejesha bidhaa ya mkopo' : 'Return credit item');
      await t.enterText(find.byType(TextField).first, '1');
      await tap(t, sw ? 'Kagua marejesho' : 'Preview return');
      expect(reads, 1);
      expect(writes, isEmpty);
      expect(
        find.text(
          sw ? 'Punguzo la deni · KES 3.50' : 'Debt reduction · KES 3.50',
        ),
        findsOneWidget,
      );
      expect(
        find.text(
          sw ? 'Pesa za kurejesha · KES 3.00' : 'Money to refund · KES 3.00',
        ),
        findsOneWidget,
      );
      await tap(t, sw ? 'Rudisha kwenye stoo' : 'Return to stock');
      await t.enterText(find.byType(TextField).last, '2');
      final record = sw ? 'Hifadhi bidhaa iliyorudishwa' : 'Record return';
      await tap(t, record);
      expect(writes, isEmpty);
      await t.enterText(find.byType(TextField).first, '1');
      await tap(t, record);
      expect(writes.length, 1);
      final sent = jsonDecode(writes.single) as Map<String, dynamic>;
      expect(sent['debt_reduction_cents'], '350');
      expect(sent['cash_cents'], '100');
      expect(sent['mpesa_cents'], '200');
      expect(sent['disposition'], 'resalable');
      await tap(t, sw ? 'Jaribu tena' : 'Try again');
      expect(writes, [writes.first, writes.first]);
      expect(reads, 1);
      expect(
        find.text(sw ? 'Bidhaa iliyorudishwa imehifadhiwa' : 'Return recorded'),
        findsOneWidget,
      );
    });
    testWidgets('older receipt from another shop is hidden sw=$sw', (t) async {
      signedIn = true;
      var attempts = 0;
      shops = (r) async {
        if (r.url.path == '/shops') return page('Demo');
        if (r.url.path.endsWith('/products'))
          return productList(owner: true, hint: '1');
        expect(
          r.url.path,
          '/shops/${current["id"]}/sales/receipts/${other["id"]}',
        );
        expect(r.method, 'GET');
        attempts++;
        return http.Response('private data', 404);
      };
      await start(t, sw);
      for (final label in [
        sw ? 'Maduka' : 'Shops',
        'Demo',
        sw ? 'Mauzo ya haraka' : 'Quick sale',
        sw ? 'Tafuta risiti' : 'Find receipt',
      ]) {
        await tap(t, label);
      }
      await t.enterText(find.byType(TextField), other['id'] as String);
      await tap(t, sw ? 'Angalia risiti' : 'View receipt');
      expect(attempts, 1);
      expect(find.text('private data'), findsNothing);
      expect(find.text(sw ? 'Rudisha bidhaa' : 'Return item'), findsNothing);
      expect(find.text(other['id'] as String), findsNothing);
    });

    testWidgets('credit picker offline recovery and permission loss sw=$sw', (
      t,
    ) async {
      signedIn = true;
      int reads = 0, creates = 0;
      shops = (r) async {
        final path = r.url.pathSegments.last;
        if (path == 'shops') return page('Demo');
        if (path == 'products') return productList(owner: true, hint: '1');
        expect(path, 'customers');
        if (r.method == 'GET') {
          if (++reads == 1) throw http.ClientException('offline');
          return http.Response(
            jsonEncode({'customers': [], 'next': null}),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        creates++;
        return http.Response('', 403);
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      await tap(t, sw ? 'Mauzo ya haraka' : 'Quick sale');
      await tap(t, sw ? 'Mkopo' : 'Credit');
      expect(
        find.text(sw ? 'Hakuna muunganisho.' : 'No connection.'),
        findsOneWidget,
      );
      await tap(t, sw ? 'Jaribu tena' : 'Try again');
      await tap(t, sw ? 'Ongeza mteja' : 'Add customer');
      final save = sw ? 'Hifadhi' : 'Save';
      await tap(t, save);
      expect(creates, 0);
      await t.enterText(find.byType(TextField), 'Private demo');
      await tap(t, save);
      expect(creates, 1);
      expect(find.text('Private demo'), findsNothing);
      expect(find.byType(TextField), findsNothing);
      expect(find.text(sw ? 'Hifadhi mauzo' : 'Record sale'), findsNothing);
    });
    for (final owner in [true, false]) {
      testWidgets('older receipt owner=$owner sw=$sw', (t) async {
        signedIn = true;
        const sale = '89345678-1234-4234-8234-123456789abc';
        const product = '12345678-1234-4234-8234-123456789abc';
        var lookups = 0;
        final refunds = <Map<String, dynamic>>[];
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products')
            return productList(owner: owner, hint: owner ? '1' : null);
          if (path == 'returns') {
            expect(r.method, 'POST');
            refunds.add(jsonDecode(r.body) as Map<String, dynamic>);
            return http.Response(
              jsonEncode({'id': refunds.single['request_id']}),
              201,
              headers: {'content-type': 'application/json'},
            );
          }
          expect(r.method, 'GET');
          expect(r.url.path, '/shops/${current["id"]}/sales/receipts/$sale');
          lookups++;
          return http.Response(
            jsonEncode({
              'id': lookups == 1 ? product : sale,
              'sold_at': '2026-12-15T16:48:45+00:00',
              'kind': 'items',
              'cash_cents': '900',
              'mpesa_cents': '100',
              'total_cents': '1000',
              'lines': [
                {
                  'product_id': product,
                  'unit': 'L',
                  'name_en': 'Tea',
                  'name_sw': 'Chai',
                  'unit_price_cents': '2000',
                  'quantity_thousandths': '500',
                  'discount_cents': '0',
                  'revenue_cents': '1000',
                },
              ],
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        };
        await start(t, sw);
        for (final label in [
          sw ? 'Maduka' : 'Shops',
          'Demo',
          sw ? 'Mauzo ya haraka' : 'Quick sale',
        ]) {
          await tap(t, label);
        }
        final lookup = sw ? 'Tafuta risiti' : 'Find receipt';
        if (!owner) {
          expect(find.text(lookup), findsNothing);
          return;
        }
        await t.enterText(find.byType(TextField), '20');
        await settle(t);
        final disabled = t.widget<OutlinedButton>(
          find.widgetWithText(OutlinedButton, lookup),
        );
        expect(disabled.onPressed, isNull);
        await t.enterText(find.byType(TextField), '');
        await settle(t);
        await tap(t, lookup);
        final view = sw ? 'Angalia risiti' : 'View receipt';
        final action = sw ? 'Rudisha bidhaa' : 'Return item';
        await t.enterText(find.byType(TextField), '../$sale');
        await tap(t, view);
        expect(lookups, 0);
        await t.enterText(find.byType(TextField), sale);
        await tap(t, view);
        expect(lookups, 1);
        expect(find.text(action), findsNothing);
        expect(find.textContaining('19:48:45'), findsNothing);
        await tap(t, view);
        expect(lookups, 2);
        expect(find.textContaining('19:48:45'), findsOneWidget);
        expect(find.text(sw ? 'Chai' : 'Tea'), findsOneWidget);
        expect(find.textContaining('KES 9.00'), findsOneWidget);
        expect(find.textContaining('KES 1.00'), findsOneWidget);
        await tap(t, action);
        await t.enterText(find.byType(TextField).first, '0.5');
        await t.enterText(find.byType(TextField).at(1), '9');
        await t.enterText(find.byType(TextField).last, '1');
        await settle(t);
        await tap(t, sw ? 'Rudisha kwenye stoo' : 'Return to stock');
        await tap(t, sw ? 'Hifadhi bidhaa iliyorudishwa' : 'Record return');
        expect(refunds.single['sale_id'], sale);
        expect(refunds.single['product_id'], product);
        await tap(t, sw ? 'Mauzo mapya' : 'New sale');
        expect(find.text(sale), findsNothing);
        expect(find.text(lookup), findsOneWidget);
      });
      testWidgets('item edits and access loss owner=$owner sw=$sw', (t) async {
        signedIn = true;
        var denied = false;
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          expect(path, 'products');
          if (denied) return http.Response('', 404);
          return productList(owner: owner, hint: owner ? '1' : null);
        };
        await start(t, sw);
        final choose = sw ? 'Chagua bidhaa' : 'Choose items';
        for (final label in [
          sw ? 'Maduka' : 'Shops',
          'Demo',
          sw ? 'Mauzo ya haraka' : 'Quick sale',
          choose,
          sw ? 'Maziwa' : 'Milk',
          sw ? 'Ongeza' : 'Add',
          sw ? 'Malipo' : 'Checkout',
          choose,
          sw ? 'Ondoa' : 'Remove',
        ]) {
          await tap(t, label);
        }
        await t.tap(find.byIcon(Icons.arrow_back).first);
        await settle(t);
        expect(find.textContaining('45.90'), findsNothing);
        expect(find.byType(TextField), findsOneWidget);
        denied = true;
        await tap(t, choose);
        expect(find.text(choose), findsNothing);
        expect(find.text(sw ? 'Maziwa' : 'Milk'), findsNothing);
      });
      testWidgets('quick item sale owner=$owner sw=$sw', (t) async {
        signedIn = true;
        var reads = 0;
        final refunds = <String>[];
        final writes = <Map<String, dynamic>>[];
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products')
            return productList(owner: owner, hint: owner ? '1' : null);
          if (r.method == 'GET') {
            expect(path, writes.last['request_id']);
            if (++reads == 1) return http.Response('', 503);
            final last = writes.last;
            return http.Response(
              jsonEncode({
                'id': path,
                'sold_at': '2026-12-31T20:59:00+00:00',
                'kind': 'items',
                'cash_cents': '1000',
                'mpesa_cents': last['mpesa_cents'],
                'total_cents': owner ? '2290' : '2295',
                'lines': [
                  {
                    ...last['lines'].single as Map,
                    'unit_price_cents': '4590',
                    'name_en': 'Milk',
                    'name_sw': 'Maziwa',
                    'revenue_cents': owner ? '2290' : '2295',
                  },
                ],
              }),
              200,
              headers: {'content-type': 'application/json'},
            );
          }
          if (path == 'returns') {
            refunds.add(r.body);
            if (refunds.length == 1) throw http.ClientException('lost refund');
            return http.Response(
              jsonEncode({'id': jsonDecode(r.body)['request_id']}),
              201,
              headers: {'content-type': 'application/json'},
            );
          }
          expect(path, 'items');
          writes.add(jsonDecode(r.body) as Map<String, dynamic>);
          if (writes.length == 1) throw http.ClientException('lost');
          return http.Response(
            jsonEncode({'id': writes.last['request_id']}),
            201,
            headers: {'content-type': 'application/json'},
          );
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Mauzo ya haraka' : 'Quick sale');
        await tap(t, sw ? 'Chagua bidhaa' : 'Choose items');
        final milk = sw ? 'Maziwa' : 'Milk';
        await tap(t, milk);
        final discount = sw ? 'Punguzo (KES)' : 'Discount (KES)';
        expect(find.text(discount), owner ? findsOneWidget : findsNothing);
        await t.enterText(find.byType(TextField).first, '0.5001');
        await tap(t, sw ? 'Ongeza' : 'Add');
        expect(writes, isEmpty);
        await t.enterText(find.byType(TextField).first, '0.5');
        if (owner) await t.enterText(find.byType(TextField).last, '0.05');
        await tap(t, sw ? 'Ongeza' : 'Add');
        final pay = sw ? 'Malipo' : 'Checkout';
        await tap(t, pay);
        expect(
          find.text(sw ? 'Mkopo' : 'Credit'),
          owner ? findsOneWidget : findsNothing,
        );
        expect(find.text(owner ? 'KES 22.90' : 'KES 22.95'), findsOneWidget);
        await tap(t, sw ? 'Gawa malipo' : 'Split payment');
        await t.enterText(find.byType(TextField), '10');
        await tap(t, sw ? 'Hifadhi mauzo' : 'Record sale');
        expect(writes.single, {
          'request_id': writes.single['request_id'],
          'cash_cents': '1000',
          'mpesa_cents': owner ? '1290' : '1295',
          'lines': [
            {
              'product_id': '12345678-1234-4234-8234-123456789abc',
              'unit': 'L',
              'quantity_thousandths': '500',
              'discount_cents': owner ? '5' : '0',
            },
          ],
        });
        expect(find.byType(TextField), findsNothing);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(writes.last, writes.first);
        expect(writes, hasLength(2));
        await tap(t, sw ? 'Angalia risiti' : 'View receipt');
        expect(find.textContaining('23:59:00'), findsNothing);
        expect(writes, hasLength(2));
        await tap(t, sw ? 'Angalia risiti' : 'View receipt');
        expect(find.textContaining('23:59:00'), findsOneWidget);
        expect(find.textContaining(milk), findsOneWidget);
        expect(writes, hasLength(2));
        final action = sw ? 'Rudisha bidhaa' : 'Return item';
        expect(find.text(action), owner ? findsOneWidget : findsNothing);
        if (owner) {
          await tap(t, action);
          final record = sw ? 'Hifadhi bidhaa iliyorudishwa' : 'Record return';
          await tap(t, record);
          expect(refunds, isEmpty);
          await tap(t, sw ? 'Rudisha kwenye stoo' : 'Return to stock');
          await t.enterText(find.byType(TextField).at(0), '0.25');
          await t.enterText(find.byType(TextField).at(1), '5');
          await t.enterText(find.byType(TextField).at(2), '6.45');
          await settle(t);
          await tap(t, record);
          expect(find.byType(TextField), findsNothing);
          expect(find.text(sw ? 'Mauzo mapya' : 'New sale'), findsNothing);
          expect(find.textContaining('0.250 L'), findsOneWidget);
          expect(find.textContaining('KES 11.45'), findsOneWidget);
          expect(find.textContaining('KES 22.90'), findsNothing);
          final submitted = jsonDecode(refunds.single);
          expect(submitted, {
            'request_id': submitted['request_id'],
            'sale_id': writes.first['request_id'],
            'product_id': '12345678-1234-4234-8234-123456789abc',
            'quantity_thousandths': '250',
            'cash_cents': '500',
            'mpesa_cents': '645',
            'disposition': 'resalable',
          });
          await tap(t, sw ? 'Jaribu tena' : 'Try again');
          expect(refunds, [refunds.first, refunds.first]);
          expect(find.textContaining('KES 11.45'), findsOneWidget);
          expect(
            find.text(
              sw ? 'Bidhaa iliyorudishwa imehifadhiwa' : 'Return recorded',
            ),
            findsOneWidget,
          );
          expect(writes, hasLength(2));
        }
        await tap(t, sw ? 'Mauzo mapya' : 'New sale');
        expect(find.text(writes.last['request_id']), findsNothing);
        expect(find.byType(TextField), findsOneWidget);
      });

      testWidgets('item credit checkout owner=$owner sw=$sw', (t) async {
        signedIn = true;
        final sales = <String>[];
        var customers = 0;
        http.Response json(Object body, [int status = 200]) => http.Response(
          jsonEncode(body),
          status,
          headers: {'content-type': 'application/json'},
        );
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products')
            return productList(owner: owner, hint: owner ? '1' : null);
          if (path == 'customers') {
            expect(owner, isTrue);
            customers++;
            return json({
              'customers': [
                {'id': other['id'], 'label': 'Demo B'},
              ],
              'next': null,
            });
          }
          expect(path, 'items');
          sales.add(r.body);
          if (sales.length == 1) throw http.ClientException('lost');
          return json({'id': jsonDecode(r.body)['request_id']}, 201);
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Mauzo ya haraka' : 'Quick sale');
        await tap(t, sw ? 'Chagua bidhaa' : 'Choose items');
        await tap(t, sw ? 'Maziwa' : 'Milk');
        await t.enterText(find.byType(TextField).first, '0.5');
        if (owner) await t.enterText(find.byType(TextField).last, '0.05');
        await tap(t, sw ? 'Ongeza' : 'Add');
        await tap(t, sw ? 'Malipo' : 'Checkout');
        final credit = sw ? 'Mkopo' : 'Credit';
        final save = sw ? 'Hifadhi mauzo' : 'Record sale';
        expect(find.text(credit), owner ? findsOneWidget : findsNothing);
        expect(customers, 0);
        if (!owner) return;
        await tap(t, credit);
        await tap(t, 'Demo B');
        final cash = find.widgetWithText(
          TextField,
          sw ? 'Pesa taslimu zilizopokelewa (KES)' : 'Cash received (KES)',
        );
        final mobile = find.widgetWithText(
          TextField,
          sw ? 'M-Pesa iliyopokelewa (KES)' : 'M-Pesa received (KES)',
        );
        await t.scrollUntilVisible(
          cash,
          120,
          scrollable: find.byType(Scrollable).first,
        );
        await settle(t);
        await t.enterText(cash, '22.90');
        await settle(t);
        await tap(t, save);
        expect(sales, isEmpty);
        await t.enterText(cash, '2');
        await t.enterText(mobile, '3.20');
        await settle(t);
        expect(find.textContaining('KES 17.70'), findsOneWidget);
        await tap(t, save);
        final body = jsonDecode(sales.single) as Map;
        expect(body['customer_id'], other['id']);
        expect(body['credit_cents'], '1770');
        expect(body['cash_cents'], '200');
        expect(body['mpesa_cents'], '320');
        expect(body['lines'].single['discount_cents'], '5');
        expect(sales.single, isNot(contains('Demo B')));
        expect(find.text('Demo B'), findsNothing);
        expect(find.textContaining('KES 17.70'), findsOneWidget);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(sales, hasLength(2));
        expect(sales.last, sales.first);
        expect(customers, 1);
      });

      testWidgets('credit checkout owner=$owner sw=$sw', (t) async {
        signedIn = true;
        final sales = <Map<String, dynamic>>[];
        final adds = <Map<String, dynamic>>[];
        int reads = 0;
        http.Response json(Object body, [int status = 200]) => http.Response(
          jsonEncode(body),
          status,
          headers: {'content-type': 'application/json'},
        );
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products')
            return productList(owner: owner, hint: owner ? '1' : null);
          if (path == 'customers') {
            expect(owner, isTrue);
            if (r.method == 'GET') {
              reads++;
              final first = r.url.query.isEmpty;
              if (!first) expect(r.url.queryParameters, {'cursor': 'x:2'});
              return json({
                'customers': [
                  {
                    'id': first ? current['id'] : other['id'],
                    'label': 'Demo B',
                  },
                ],
                'next': first ? 'x:2' : null,
              });
            }
            adds.add(jsonDecode(r.body) as Map<String, dynamic>);
            if (adds.length == 1) throw http.ClientException('lost');
            return json({'id': adds.last['request_id']}, 201);
          }
          expect(path, 'amount');
          sales.add(jsonDecode(r.body) as Map<String, dynamic>);
          if (sales.length == 1) throw http.ClientException('lost');
          return json({'id': sales.last['request_id']}, 201);
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Mauzo ya haraka' : 'Quick sale');
        final credit = sw ? 'Mkopo' : 'Credit';
        final save = sw ? 'Hifadhi mauzo' : 'Record sale';
        expect(find.text(credit), owner ? findsOneWidget : findsNothing);
        expect(reads, 0);
        if (!owner) return;
        await t.enterText(find.byType(TextField), '10.25');
        await settle(t);
        await tap(t, credit);
        await tap(t, sw ? 'Ukurasa unaofuata' : 'Next page');
        await tap(t, 'Demo B');
        final cash = find.widgetWithText(
          TextField,
          sw ? 'Pesa taslimu zilizopokelewa (KES)' : 'Cash received (KES)',
        );
        final mobile = find.widgetWithText(
          TextField,
          sw ? 'M-Pesa iliyopokelewa (KES)' : 'M-Pesa received (KES)',
        );
        Future<void> reveal(Finder target) async {
          await t.scrollUntilVisible(
            target,
            120,
            scrollable: find.byType(Scrollable).first,
          );
          await settle(t);
        }

        await reveal(cash);
        await t.enterText(cash, '11');
        await settle(t);
        await reveal(find.text(save));
        await tap(t, save);
        expect(sales, isEmpty);
        await t.enterText(cash, '2');
        await t.enterText(mobile, '3.20');
        await settle(t);
        expect(find.textContaining('KES 5.05'), findsOneWidget);
        await tap(t, save);
        expect(sales.single['credit_cents'], '505');
        expect(sales.single['cash_cents'], '200');
        expect(sales.single['mpesa_cents'], '320');
        expect(sales.single['customer_id'], other['id']);
        expect(sales.single.containsKey('label'), isFalse);
        expect(find.textContaining('Demo B'), findsNothing);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(sales.last, sales.first);
        await tap(t, sw ? 'Mauzo mapya' : 'New sale');
        await t.enterText(find.byType(TextField), '12');
        await settle(t);
        await tap(t, credit);
        await tap(t, sw ? 'Ongeza mteja' : 'Add customer');
        await t.enterText(find.byType(TextField), 'Demo C');
        await settle(t);
        await tap(t, sw ? 'Hifadhi' : 'Save');
        expect(find.byType(TextField), findsNothing);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(adds, hasLength(2));
        expect(adds.first, adds.last);
        expect(adds.first['label'], 'Demo C');
        await reveal(find.text(save));
        await tap(t, save);
        expect(sales.last['customer_id'], adds.first['request_id']);
        expect(sales.last['credit_cents'], '1200');
        expect(sales.last['cash_cents'], '0');
        expect(sales.last['mpesa_cents'], '0');
        expect(t.takeException(), isNull);
      });
      testWidgets('quick amount sale owner=$owner sw=$sw', (t) async {
        signedIn = true;
        final writes = <Map<String, dynamic>>[];
        shops = (r) async {
          final path = r.url.pathSegments.last;
          if (path == 'shops') return page('Demo');
          if (path == 'products')
            return productList(owner: owner, hint: owner ? '1' : null);
          expect(path, 'amount');
          writes.add(jsonDecode(r.body) as Map<String, dynamic>);
          if (writes.length == 1) throw http.ClientException('lost');
          if (writes.length == 2) return http.Response('', 400);
          if (writes.length == 5) return http.Response('', 409);
          return http.Response(
            jsonEncode({'id': writes.last['request_id']}),
            201,
            headers: {'content-type': 'application/json'},
          );
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Mauzo ya haraka' : 'Quick sale');
        final save = sw ? 'Hifadhi mauzo' : 'Record sale';
        final next = sw ? 'Mauzo mapya' : 'New sale';
        await t.enterText(find.byType(TextField), '1.001');
        await settle(t);
        await tap(t, save);
        expect(writes, isEmpty);
        await t.enterText(find.byType(TextField), '4.25');
        await settle(t);
        await tap(t, sw ? 'Gawa malipo' : 'Split payment');
        await t.enterText(find.byType(TextField).last, '2');
        await settle(t);
        await tap(t, save);
        expect(writes.single['cash_cents'], '200');
        expect(writes.single['mpesa_cents'], '225');
        expect(find.byType(TextField), findsNothing);
        expect(find.text(next), findsNothing);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(writes.last, writes.first);
        expect(find.byType(TextField), findsNothing);
        expect(find.text(next), findsNothing);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(writes.last, writes.first);
        expect(find.text('KES 4.25'), findsOneWidget);
        await tap(t, next);
        await t.enterText(find.byType(TextField), '2');
        await settle(t);
        await tap(t, 'M-Pesa');
        await tap(t, save);
        expect(writes.last['mpesa_cents'], '200');
        expect(writes.last['request_id'], isNot(writes.first['request_id']));
        await tap(t, next);
        await t.enterText(find.byType(TextField), '5');
        await settle(t);
        await tap(t, save);
        expect(writes.last['cash_cents'], '500');
        expect(find.text(next), findsNothing);
        expect(find.text(save), findsNothing);
        expect(writes.length, 5);
        expect(t.takeException(), isNull);
      });
      testWidgets(
        'opening balances protected review and retry owner=$owner sw=$sw',
        (t) async {
          signedIn = true;
          final writes = <Map<String, dynamic>>[];
          Map<String, Object?>? head;
          int reads = 0;
          http.Response reply(Object o, [int status = 200]) => http.Response(
            jsonEncode(o),
            status,
            headers: {'content-type': 'application/json'},
          );
          shops = (r) async {
            final path = r.url.pathSegments.last;
            if (path == 'shops') return page('Demo');
            if (path == 'products')
              return productList(owner: owner, hint: owner ? '1' : null);
            expect(owner, isTrue);
            if (r.method == 'GET') {
              expect(path, 'opening-balances');
              if (++reads == 1) throw http.ClientException('offline');
              if (reads == 5) return http.Response('', 403);
              return reply({
                'openings': [if (head != null) head],
              });
            }
            writes.add(jsonDecode(r.body) as Map<String, dynamic>);
            final write = writes.last;
            if (writes.length == 1) throw http.ClientException('lost response');
            if (writes.length == 4) return http.Response('', 409);
            head = {
              'kind': 'bank',
              'id': write['request_id'],
              'cents': write['cents'],
              'reversed': path == 'opening-reversals',
            };
            return reply({'id': write['request_id']}, 201);
          };
          await start(t, sw);
          await tap(t, sw ? 'Maduka' : 'Shops');
          await tap(t, 'Demo');
          final entry = find.byTooltip(
            sw ? 'Salio la mwanzo' : 'Opening balances',
          );
          expect(entry, owner ? findsOneWidget : findsNothing);
          if (!owner) return;
          await t.tap(entry);
          await settle(t);
          final retry = sw ? 'Jaribu tena' : 'Try again';
          await tap(t, retry);
          final bank = sw ? 'Benki' : 'Bank';
          final review = sw ? 'Kagua' : 'Review';
          final confirm = sw ? 'Thibitisha' : 'Confirm';
          await tap(t, bank);
          await t.enterText(find.byType(TextField), '1.001');
          await tap(t, review);
          expect(find.text(confirm), findsNothing);
          await t.enterText(find.byType(TextField), '-1200.09');
          await tap(t, review);
          expect(find.text('KES -1,200.09'), findsOneWidget);
          expect(writes, isEmpty);
          await tap(t, confirm);
          await tap(t, retry);
          expect(writes.length, 2);
          expect(writes.first, writes.last);
          expect(writes.first['cents'], '-120009');
          await tap(t, bank);
          expect(find.byType(TextField), findsNothing);
          expect(writes.length, 2);
          await tap(t, confirm);
          expect(writes.last['opening_id'], writes.first['request_id']);
          await tap(t, bank);
          await t.enterText(find.byType(TextField), '1');
          await tap(t, review);
          await tap(t, confirm);
          expect(writes.last['after_reversal'], writes[2]['request_id']);
          expect(find.text(confirm), findsNothing);
          await tap(t, sw ? 'Onyesha salio upya' : 'Refresh balances');
          expect(reads, 5);
          expect(find.text(bank), findsNothing);
          expect(find.text('KES 1.00'), findsNothing);
          expect(writes.length, 4);
        },
      );
    }
    testWidgets('stock adjustment review, replay and stale count sw=$sw', (
      t,
    ) async {
      signedIn = true;
      final writes = <Map<String, dynamic>>[];
      int stocks = 0;
      shops = (r) async {
        if (r.url.path == '/shops') return page('Demo');
        if (r.url.path.endsWith('/products'))
          return productList(owner: true, hint: '1');
        if (r.url.path.endsWith('/adjustments')) {
          expect(r.method, 'POST');
          expect(r.headers['x-csrftoken'], 'a' * 32);
          writes.add(jsonDecode(r.body) as Map<String, dynamic>);
          if (writes.length == 1) throw http.ClientException('lost');
          if (writes.length == 3) return http.Response('', 409);
          return http.Response(
            jsonEncode({'id': writes.last['request_id']}),
            201,
            headers: {'content-type': 'application/json'},
          );
        }
        stocks++;
        return http.Response(
          jsonEncode({
            'stock': [
              {
                'id': '12345678-1234-4234-8234-123456789def',
                'name_en': 'Tea',
                'name_sw': 'Chai',
                'unit': 'kg',
                'sell_price_cents': '150',
                'quantity_thousandths': stocks == 1 ? '1250' : '1000',
                'negative': false,
                'sequence': stocks.toString(),
                'value_cents': '200',
                'reorder_thousandths': '0',
              },
            ],
            'next': null,
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
      final adjust = sw ? 'Rekebisha idadi' : 'Adjust stock';
      final review = sw ? 'Kagua' : 'Review';
      final confirm = sw ? 'Thibitisha' : 'Confirm';
      await tap(t, adjust);
      await tap(t, sw ? 'Uharibifu' : 'Damage');
      await t.enterText(find.byType(TextField), '0');
      await tap(t, review);
      expect(writes, isEmpty);
      expect(find.text(confirm), findsNothing);
      await t.enterText(find.byType(TextField), '0.250');
      await tap(t, review);
      expect(find.text('1.000 kg'), findsOneWidget);
      expect(writes, isEmpty);
      await tap(t, confirm);
      expect(writes.single['reason'], 'damage');
      expect(writes.single['quantity_thousandths'], '250');
      expect(find.byType(TextField), findsNothing);
      await tap(t, sw ? 'Jaribu tena' : 'Try again');
      expect(writes.length, 2);
      expect(writes.last, writes.first);
      expect(stocks, 2);
      await tap(t, adjust);
      await tap(t, sw ? 'Hesabu' : 'Count');
      await t.enterText(find.byType(TextField), '0');
      await tap(t, review);
      await tap(t, confirm);
      expect(writes.last['reason'], 'count');
      expect(writes.last['sequence'], '2');
      expect(writes.last['quantity_thousandths'], '0');
      expect(find.text(confirm), findsNothing);
      await tap(t, sw ? 'Onyesha bidhaa upya' : 'Refresh stock');
      expect(stocks, 3);
      expect(writes.length, 3);
      expect(t.takeException(), isNull);
    });
    for (final owner in [true, false]) {
      testWidgets('supplier access, search and retry sw=$sw owner=$owner', (
        t,
      ) async {
        signedIn = true;
        final writes = <String>[];
        final queries = <Map<String, String>>[];
        shops = (r) async {
          if (r.url.path == '/shops') return page('Demo');
          if (r.url.path.endsWith('/products'))
            return productList(owner: owner, hint: owner ? '1' : null);
          if (r.url.path.endsWith('/stock'))
            return http.Response(
              jsonEncode({'stock': [], 'next': null}),
              200,
              headers: {'content-type': 'application/json'},
            );
          expect(r.url.path.endsWith('/suppliers'), isTrue);
          if (r.method == 'POST') {
            expect(owner, isTrue);
            writes.add(r.body);
            if (writes.length == 1) throw http.ClientException('lost');
            return http.Response(
              jsonEncode({'id': jsonDecode(r.body)['request_id']}),
              201,
              headers: {'content-type': 'application/json'},
            );
          }
          queries.add(r.url.queryParameters);
          final q = queries.last;
          return http.Response(
            jsonEncode({
              'suppliers': [
                if (q['cursor'] == null)
                  {
                    'id': '12345678-1234-4234-8234-123456789def',
                    'name': writes.isEmpty ? 'Kahawa' : 'Chai',
                  },
              ],
              'next': q.containsKey('q') && !q.containsKey('cursor')
                  ? 'more'
                  : null,
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
        expect(
          find.text(sw ? 'Ununuzi mpya' : 'New purchase'),
          owner ? findsOneWidget : findsNothing,
        );
        await tap(t, sw ? 'Wasambazaji' : 'Suppliers');
        expect(find.text('Kahawa'), findsOneWidget);
        await t.enterText(find.byType(TextField), ' Kah ');
        await tap(t, sw ? 'Tafuta' : 'Search');
        expect(queries.last, {'q': 'Kah'});
        await tap(t, sw ? 'Ukurasa unaofuata' : 'Next page');
        expect(queries.last, {'q': 'Kah', 'cursor': 'more'});
        expect(find.text('Kahawa'), findsNothing);
        final add = sw ? 'Ongeza msambazaji' : 'Add supplier';
        expect(find.text(add), owner ? findsOneWidget : findsNothing);
        if (owner) {
          await tap(t, add);
          await t.enterText(find.byType(TextField), 'Chai');
          await tap(t, sw ? 'Hifadhi' : 'Save');
          expect(writes.length, 1);
          expect(t.widget<TextField>(find.byType(TextField)).enabled, isFalse);
          await tap(t, sw ? 'Jaribu tena' : 'Try again');
          expect(writes.length, 2);
          expect(writes.last, writes.first);
          expect(queries.last, isEmpty);
          expect(find.text('Chai'), findsOneWidget);
        }
        expect(t.takeException(), isNull);
      });
    }
    for (final owner in [true, false]) {
      testWidgets('stock, paging and revocation sw=$sw owner=$owner', (
        t,
      ) async {
        signedIn = true;
        var denied = false;
        final seen = <Map<String, String>>[];
        shops = (r) async {
          if (r.url.path == '/shops') return page('Demo');
          if (r.url.path.endsWith('/products')) {
            return productList(owner: owner, hint: owner ? '1' : null);
          }
          expect(r.method, 'GET');
          expect(r.headers.containsKey('authorization'), isFalse);
          if (denied) return http.Response('', 404);
          final query = r.url.queryParameters;
          seen.add(query);
          final low = query.containsKey('low');
          final more = query.containsKey('cursor');
          return http.Response(
            jsonEncode({
              'stock': [
                if (!more)
                  {
                    'id': '12345678-1234-4234-8234-123456789def',
                    'name_en': 'Tea',
                    'name_sw': 'Chai',
                    'sell_price_cents': '150',
                    'unit': 'kg',
                    'quantity_thousandths': low ? '1500' : '-125',
                    'negative': !low,
                    if (owner) ...{
                      'sequence': '1',
                      'value_cents': low ? '9223372036854775807' : null,
                      'reorder_thousandths': '1500',
                    },
                  },
              ],
              'next': more ? null : 'more',
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
        expect(
          find.text(sw ? 'Mizigo yangu' : 'My deliveries'),
          owner ? findsNothing : findsOneWidget,
        );
        expect(
          find.text(sw ? 'Ununuzi uliopita' : 'Purchase history'),
          owner ? findsOneWidget : findsNothing,
        );
        expect(seen.single, isEmpty);
        expect(find.text(sw ? 'Chai' : 'Tea'), findsOneWidget);
        expect(find.text('-0.125 kg'), findsOneWidget);
        expect(find.text(sw ? 'Salio hasi' : 'Negative stock'), findsOneWidget);
        expect(
          find.text(sw ? 'Thamani haijulikani' : 'Value unknown'),
          owner ? findsOneWidget : findsNothing,
        );
        expect(
          find.text(sw ? 'Rekebisha idadi' : 'Adjust stock'),
          owner ? findsOneWidget : findsNothing,
        );
        final lowTitle = sw ? 'Bidhaa chache' : 'Low stock';
        expect(find.text(lowTitle), owner ? findsOneWidget : findsNothing);
        if (owner) {
          await tap(t, lowTitle);
          expect(find.text('1.500 kg'), findsOneWidget);
          expect(find.text('KES 92,233,720,368,547,758.07'), findsOneWidget);
        }
        await tap(t, sw ? 'Ukurasa unaofuata' : 'Next page');
        expect(seen.last, {'cursor': 'more', if (owner) 'low': '1'});
        expect(
          find.text(sw ? 'Hakuna bidhaa' : 'No matching stock'),
          findsOneWidget,
        );
        expect(find.textContaining('KES'), findsNothing);
        denied = true;
        await tap(t, sw ? 'Ukurasa wa kwanza' : 'First page');
        expect(find.text('Demo'), findsNothing);
        expect(find.textContaining('KES'), findsNothing);
        expect(t.takeException(), isNull);
      });
    }

    testWidgets(
      'stock drops old values while refreshing and on role loss sw=$sw',
      (t) async {
        signedIn = true;
        final waiting = Completer<http.Response>();
        int requests = 0;
        http.Response balances(bool owner) => http.Response(
          jsonEncode({
            'stock': [
              {
                'id': '12345678-1234-4234-8234-123456789def',
                'name_en': 'Tea',
                'name_sw': 'Chai',
                'sell_price_cents': '150',
                'unit': 'kg',
                'quantity_thousandths': '1000',
                'negative': false,
                if (owner) ...{
                  'sequence': '2',
                  'value_cents': '121',
                  'reorder_thousandths': '0',
                },
              },
            ],
            'next': null,
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
        shops = (r) async {
          if (r.url.path == '/shops') return page('Demo');
          if (r.url.path.endsWith('/products')) {
            return productList(owner: true, hint: '1');
          }
          requests++;
          if (requests == 2) return waiting.future;
          return balances(requests == 1);
        };
        await start(t, sw);
        await tap(t, sw ? 'Maduka' : 'Shops');
        await tap(t, 'Demo');
        await tap(t, sw ? 'Bidhaa zilizopo' : 'Stock');
        expect(find.text('KES 1.21'), findsOneWidget);
        final refresh = find.text(sw ? 'Onyesha bidhaa upya' : 'Refresh stock');
        await t.ensureVisible(refresh);
        await t.tap(refresh);
        await t.pump();
        expect(find.text('KES 1.21'), findsNothing);
        expect(find.byType(LinearProgressIndicator), findsOneWidget);
        waiting.completeError(http.ClientException('offline'));
        await settle(t);
        expect(find.text('KES 1.21'), findsNothing);
        await tap(t, sw ? 'Jaribu tena' : 'Try again');
        expect(requests, 3);
        expect(find.text('Demo'), findsNothing);
        expect(find.textContaining('KES'), findsNothing);
      },
    );

    testWidgets('open shop, search by name and exact barcode, go back sw=$sw', (
      t,
    ) async {
      signedIn = true;
      final seen = <Map<String, String>>[];
      shops = (r) async {
        if (r.url.path == '/shops') return page('Demo');
        seen.add(r.url.queryParameters);
        return productList(empty: seen.length == 3);
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      expect(find.text(sw ? 'Maziwa' : 'Milk'), findsOneWidget);
      expect(find.text('KES 45.90'), findsOneWidget);
      expect(find.textContaining('00123'), findsOneWidget);
      await t.enterText(find.byType(TextField), '  Maziwa  ');
      await t.testTextInput.receiveAction(TextInputAction.search);
      await t.pumpAndSettle();
      await tap(t, sw ? 'Msimbo pau' : 'Barcode');
      await t.enterText(find.byType(TextField), '00123');
      await t.tap(find.byIcon(Icons.search));
      await t.pumpAndSettle();
      expect(seen, [
        {},
        {'q': 'Maziwa'},
        {'barcode': '00123'},
      ]);
      expect(
        find.text(sw ? 'Hakuna bidhaa zilizopatikana.' : 'No products found.'),
        findsOneWidget,
      );
      await t.tap(find.byIcon(Icons.arrow_back));
      await t.pumpAndSettle();
      expect(find.text('Demo'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(posted, isEmpty);
      expect(t.takeException(), isNull);
    });
  }
  testWidgets('reuse applied query on next page and retry, hide on resume', (
    t,
  ) async {
    signedIn = true;
    final pendingPage = Completer<http.Response>();
    shops = (r) async => r.url.path == '/shops' ? page('Demo') : productList();
    await start(t);
    await tap(t, 'Shops');
    await tap(t, 'Demo');
    shops = (r) async => productList(next: 'cur');
    await t.enterText(find.byType(TextField), 'Milk');
    await t.tap(find.byIcon(Icons.search));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField), 'dirty');
    final seen = <Map<String, String>>[];
    shops = (r) {
      seen.add(r.url.queryParameters);
      return pendingPage.future;
    };
    await t.tap(find.text('Next page'));
    await t.pump();
    expect(find.text('Loading products…'), findsOneWidget);
    expect(find.text('Milk'), findsNothing);
    pendingPage.completeError(http.ClientException('private'));
    await t.pumpAndSettle();
    expect(find.text('No connection.'), findsOneWidget);
    shops = (r) async {
      seen.add(r.url.queryParameters);
      return productList();
    };
    await tap(t, 'Try again');
    expect(seen, List.filled(2, {'q': 'Milk', 'cursor': 'cur'}));
    expect(find.text('KES 45.90'), findsOneWidget);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await t.pump();
    expect(find.text('KES 45.90'), findsNothing);
    signedIn = false;
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
    expect(find.text('Send code'), findsOneWidget);
  });

  for (final status in [401, 403, 404]) {
    testWidgets('denied products drop old shop names after $status', (t) async {
      signedIn = true;
      shops = (r) async =>
          r.url.path == '/shops' ? page('Demo') : productList();
      await start(t);
      await tap(t, 'Shops');
      await tap(t, 'Demo');
      expect(find.text('Milk'), findsOneWidget);
      shops = (r) async => http.Response('private', status);
      signedIn = status != 401;
      await tap(t, 'Refresh products');
      expect(find.text('Milk'), findsNothing);
      expect(find.text('Demo'), findsNothing);
      expect(find.textContaining('private'), findsNothing);
      expect(find.byType(TextField), findsNothing);
      await t.tap(find.byIcon(Icons.arrow_back));
      await t.pumpAndSettle();
      expect(find.text('Demo'), findsNothing);
      expect(
        find.text(status == 401 ? 'Send code' : 'This browser'),
        findsOneWidget,
      );
    });
  }

  testWidgets('double tap during search cannot replace the real response', (
    t,
  ) async {
    signedIn = true;
    shops = (r) async =>
        r.url.path == '/shops' ? page('Demo') : productList(empty: true);
    await start(t);
    await tap(t, 'Shops');
    await tap(t, 'Demo');
    expect(find.text('No products yet.'), findsOneWidget);
    final result = Completer<http.Response>();
    shops = (_) => result.future;
    await t.tap(find.byIcon(Icons.search));
    await t.tap(find.byIcon(Icons.search));
    await t.pump();
    expect(find.text('Loading products…'), findsOneWidget);
    result.complete(productList());
    await t.pumpAndSettle();
    expect(find.text('Milk'), findsOneWidget);
    await tap(t, 'Kiswahili');
    expect(find.text('Maziwa'), findsOneWidget);
  });

  for (final sw in [false, true]) {
    testWidgets('owner can search archives from empty catalog sw=$sw', (
      t,
    ) async {
      signedIn = true;
      final queries = <Map<String, String>>[];
      shops = (r) async {
        if (r.url.path == '/shops') return page('Demo');
        final params = r.url.queryParameters;
        queries.add(params);
        return productList(
          empty: !params.containsKey('archived'),
          owner: true,
          hint: '1',
        );
      };
      await start(t, sw);
      await tap(t, sw ? 'Maduka' : 'Shops');
      await tap(t, 'Demo');
      final archive = sw ? 'Zilizohifadhiwa' : 'Archived';
      await tap(t, archive);
      expect(find.text(sw ? 'Maziwa' : 'Milk'), findsOneWidget);
      await t.enterText(find.byType(TextField), 'ilk');
      await t.tap(find.byIcon(Icons.search));
      await t.pumpAndSettle();
      await tap(t, archive);
      expect(queries, [
        {},
        {'archived': '1'},
        {'archived': '1', 'q': 'ilk'},
        {'q': 'ilk'},
      ]);
      expect(t.takeException(), isNull);
    });
  }
  testWidgets(
    'missing, malformed or contradictory management hints cannot expose archives',
    (t) async {
      signedIn = true;
      shops = (r) async =>
          r.url.path == '/shops' ? page('Demo') : productList();
      await start(t);
      await tap(t, 'Shops');
      await tap(t, 'Demo');
      expect(find.text('Archived'), findsNothing);
      for (final reply in [
        productList(owner: true),
        productList(owner: true, hint: 'true'),
        productList(hint: '1'),
      ]) {
        shops = (_) async => reply;
        await tap(t, 'Refresh products');
        expect(find.text('Archived'), findsNothing);
      }
    },
  );

  testWidgets('lost role on save removes shop and edit fields', (t) async {
    signedIn = true;
    int writes = 0;
    shops = (r) async {
      if (r.method == 'POST') {
        writes++;
        expect(r.headers['x-csrftoken'], 'a' * 32);
        expect(jsonDecode(r.body)['sell_price_cents'], '4590');
        return http.Response('private', 403);
      }
      return r.url.path == '/shops'
          ? page('Demo')
          : productList(owner: true, hint: '1');
    };
    await start(t);
    await tap(t, 'Shops');
    await tap(t, 'Demo');
    await tap(t, 'Edit');
    await tap(t, 'Save');
    expect(writes, 1);
    expect(find.text('Demo'), findsNothing);
    expect(find.text('Milk'), findsNothing);
    expect(find.text('private'), findsNothing);
    expect(find.byType(TextField), findsNothing);
    expect(find.text('Could not load shops.'), findsOneWidget);
  });

  testWidgets(
    'owner CSV review resumes only for a current owner after reauthentication',
    (t) async {
      signedIn = true;
      bool owner = true;
      final requests = <String>[];
      shops = (r) async {
        if (r.url.path == '/shops') return page('Demo');
        if (r.method == 'POST') {
          requests.add(r.url.path.split('/').last);
          return respondToImport(r);
        }
        return productList(owner: owner, hint: owner ? '1' : null);
      };
      fakePicker(t);
      await start(t);
      Future<void> browse() async {
        await tap(t, 'Shops');
        await tap(t, 'Demo');
      }

      Future<void> resume() async {
        t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
        await t.pump();
        expect(find.textContaining('Rice'), findsNothing);
        t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
        await t.pumpAndSettle();
        await browse();
      }

      await browse();
      await tap(t, 'Import CSV');
      await tap(t, 'Choose CSV');
      expect(requests, isEmpty);
      await tap(t, 'Preview');
      expect(find.textContaining('Rice'), findsOneWidget);
      await resume();
      expect(find.textContaining('Rice'), findsOneWidget);
      await tap(t, 'Confirm');
      expect(requests, ['preview', 'confirm']);
      expect(find.text('Milk'), findsOneWidget);
      await tap(t, 'Import CSV');
      await tap(t, 'Choose CSV');
      await tap(t, 'Preview');
      owner = false;
      await resume();
      expect(find.textContaining('Rice'), findsNothing);
      expect(find.text('Import CSV'), findsNothing);
      owner = true;
      await resume();
      expect(find.text('Import CSV'), findsOneWidget);
      expect(find.textContaining('Rice'), findsNothing);
      expect(requests, ['preview', 'confirm', 'preview']);
    },
  );

  testWidgets('a CSV never follows the user to another shop or device', (
    t,
  ) async {
    signedIn = true;
    var second = false;
    shops = (r) async {
      if (r.url.path == '/shops')
        return second
            ? http.Response(
                jsonEncode({
                  'shops': [
                    {'id': other['id'], 'name': 'Second'},
                  ],
                  'next': null,
                }),
                200,
                headers: {'content-type': 'application/json'},
              )
            : page('Demo');
      if (r.method == 'POST') {
        expect(second || changedDevice, isFalse);
        return respondToImport(r);
      }
      return productList(owner: true, hint: '1');
    };
    fakePicker(t);
    await start(t);
    await tap(t, 'Shops');
    await tap(t, 'Demo');
    await tap(t, 'Import CSV');
    await tap(t, 'Choose CSV');
    await tap(t, 'Preview');
    Future<void> resume() async {
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await t.pump();
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await t.pumpAndSettle();
      await tap(t, 'Shops');
      await tap(t, second ? 'Second' : 'Demo');
    }

    second = true;
    await resume();
    expect(find.textContaining('other shop'), findsOneWidget);
    expect(find.textContaining('Rice'), findsNothing);
    expect(find.text('Confirm'), findsNothing);
    second = false;
    await resume();
    expect(find.textContaining('Rice'), findsOneWidget);
    changedDevice = true;
    await resume();
    expect(find.textContaining('Rice'), findsNothing);
    expect(find.text('Import CSV'), findsOneWidget);
  });

  testWidgets(
    'drop photo selection after ownership change before showing the product',
    (t) async {
      signedIn = true;
      bool owner = true;
      const photo = MethodChannel('ke.shop.ideal_invention/photo');
      final messenger = t.binding.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(photo, (_) async => markedJpeg());
      addTearDown(() => messenger.setMockMethodCallHandler(photo, null));
      shops = (r) async {
        expect(r.method, 'GET');
        if (r.url.path == '/shops') return page('Demo');
        if (r.url.path.endsWith('/photo')) return http.Response('', 404);
        return productList(owner: owner, hint: owner ? '1' : null);
      };
      await start(t);
      Future<void> open() async {
        await tap(t, 'Shops');
        await tap(t, 'Demo');
        await tap(t, 'Product photo');
      }

      Future<void> resume() async {
        t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
        await t.pump();
        t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
        await t.pumpAndSettle();
        await open();
      }

      await open();
      await tap(t, 'Choose photo');
      expect(find.text('Save photo'), findsOneWidget);
      owner = false;
      await resume();
      expect(find.text('Choose photo'), findsNothing);
      expect(find.byType(Image), findsNothing);
      owner = true;
      await resume();
      expect(find.text('Choose photo'), findsOneWidget);
      expect(find.text('Save photo'), findsNothing);
    },
  );
  testWidgets('changing language keeps a pending code and sends nothing', (
    t,
  ) async {
    await start(t);
    await submit(t, phone);
    expect(find.text('Verify code'), findsOneWidget);
    await tap(t, 'Kiswahili');
    expect(find.text('Thibitisha msimbo'), findsOneWidget);
    await tap(t, 'English');
    expect(find.text('Verify code'), findsOneWidget);
    expect(reads, 1);
    expect(posted, ['/auth/otp/request']);
    await submit(t, code);
    await tap(t, 'Kiswahili');
    expect(find.text('Kivinjari hiki'), findsOneWidget);
    expect(reads, 2);
    expect(posted, ['/auth/otp/request', '/auth/otp/verify']);
  });

  for (final sw in [false, true]) {
    testWidgets('shop navigation handles loading, offline and retry sw=$sw', (
      t,
    ) async {
      signedIn = true;
      final waiting = Completer<http.Response>();
      shops = (_) => waiting.future;
      await start(t, sw);
      await t.tap(find.text(sw ? 'Maduka' : 'Shops'));
      await t.pump();
      expect(
        find.text(sw ? 'Inapakia maduka…' : 'Loading shops…'),
        findsOneWidget,
      );
      waiting.completeError(http.ClientException('private'));
      await t.pumpAndSettle();
      expect(
        find.text(sw ? 'Hakuna muunganisho.' : 'No connection.'),
        findsOneWidget,
      );
      final retry = sw ? 'Jaribu tena' : 'Try again';
      shops = (_) async => http.Response('private', 503);
      await tap(t, retry);
      expect(
        find.text(
          sw ? 'Imeshindikana kupakia maduka.' : 'Could not load shops.',
        ),
        findsOneWidget,
      );
      expect(find.textContaining('private'), findsNothing);
      shops = (_) async => page();
      await tap(t, retry);
      expect(
        find.text(sw ? 'Hakuna maduka bado.' : 'No shops yet.'),
        findsOneWidget,
      );
      await t.tap(find.byIcon(Icons.arrow_back));
      await t.pumpAndSettle();
      expect(find.text(sw ? 'Kivinjari hiki' : 'This browser'), findsOneWidget);
      expect(posted, isEmpty);
      expect(t.takeException(), isNull);
    });
  }
  testWidgets('desktop density keeps shop and navigation targets at least 48', (
    t,
  ) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.linux;
    try {
      signedIn = true;
      shops = (_) async => page('Test', 'cursor');
      await start(t);
      void check(Finder item) {
        final size = t.getSize(item);
        expect(size.width, greaterThanOrEqualTo(48));
        expect(size.height, greaterThanOrEqualTo(48));
      }

      check(
        find.ancestor(
          of: find.text('Shops'),
          matching: find.bySubtype<TextButton>(),
        ),
      );
      check(find.byTooltip('Refresh devices'));
      await tap(t, 'Shops');
      check(find.byTooltip('Back'));
      check(find.byType(FilledButton));
      await tap(t, 'Kiswahili');
      expect(find.text('Ukurasa unaofuata'), findsOneWidget);
    } finally {
      debugDefaultTargetPlatformOverride = null;
    }
  });

  testWidgets('refresh after revocation removes shop data before reply', (
    t,
  ) async {
    signedIn = true;
    shops = (_) async => page('First');
    await start(t);
    await tap(t, 'Shops');
    expect(find.text('First'), findsOneWidget);
    final pendingPage = Completer<http.Response>();
    shops = (_) => pendingPage.future;
    await t.tap(find.text('Refresh shops'));
    await t.tap(find.text('Refresh shops'));
    await t.pump();
    expect(find.text('First'), findsNothing);
    signedIn = false;
    expect(find.text('Loading shops…'), findsOneWidget);
    pendingPage.complete(http.Response('private', 401));
    await t.pumpAndSettle();
    expect(find.textContaining('Session expired'), findsOneWidget);
    expect(find.textContaining('private'), findsNothing);
    await t.tap(find.byIcon(Icons.arrow_back));
    await t.pumpAndSettle();
    expect(find.text('Send code'), findsOneWidget);
  });

  testWidgets('paging drops old names and resume rechecks access', (t) async {
    signedIn = true;
    shops = (r) async => r.url.queryParameters['cursor'] == 'opaque'
        ? page('Second')
        : page('First', 'opaque');
    await start(t);
    await tap(t, 'Shops');
    expect(find.text('First'), findsOneWidget);
    await tap(t, 'Next page');
    expect(find.text('Second'), findsOneWidget);
    expect(find.text('First'), findsNothing);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await t.pump();
    expect(find.text('Second'), findsNothing);
    signedIn = false;
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
    expect(find.text('Send code'), findsOneWidget);
  });

  for (final sw in [false, true]) {
    testWidgets('login, confirm other device removal and sign out, sw=$sw', (
      t,
    ) async {
      await start(t, sw);
      final send = sw ? 'Tuma msimbo' : 'Send code';
      expect(find.text(send), findsOneWidget);
      await submit(t, phone);
      await submit(t, '2' * 6);
      expect(find.textContaining('untrusted'), findsNothing);
      expect(
        find.text(sw ? 'Thibitisha msimbo' : 'Verify code'),
        findsOneWidget,
      );
      await submit(t, code);
      expect(find.text(sw ? 'Kivinjari hiki' : 'This browser'), findsOneWidget);
      expect(find.textContaining(current['id'] as String), findsNothing);
      expect(find.textContaining('00:05'), findsOneWidget);
      final revoke = sw ? 'Ondoa ufikiaji' : 'Revoke access';
      await tap(t, revoke);
      await tap(t, sw ? 'Ghairi' : 'Cancel');
      expect(hasOther, isTrue);
      await tap(t, revoke);
      await tap(t, sw ? 'Thibitisha' : 'Confirm');
      expect(hasOther, isFalse);
      expect(find.text(revoke), findsNothing);
      await tap(t, sw ? 'Toka' : 'Sign out');
      expect(signedIn, isFalse);
      expect(find.text(send), findsOneWidget);
      expect(t.takeException(), isNull);
    });
  }
  testWidgets(
    'a lost login response is recovered without sending another proof',
    (t) async {
      lost = true;
      await start(t);
      await submit(t, phone);
      await submit(t, code);
      expect(find.text('This browser'), findsOneWidget);
      expect(posted, ['/auth/otp/request', '/auth/otp/verify']);
    },
  );
  testWidgets(
    'startup failure keeps sign-in closed until retry confirms state',
    (t) async {
      unavailable = true;
      await start(t);
      expect(find.byType(TextField), findsNothing);
      expect(find.textContaining('untrusted'), findsNothing);
      signedIn = true;
      unavailable = false;
      await tap(t, 'Try again');
      expect(find.text('This browser'), findsOneWidget);
    },
  );
  testWidgets(
    'resume revalidates an existing session and clears revoked access',
    (t) async {
      signedIn = true;
      await start(t);
      expect(find.text('This browser'), findsOneWidget);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await t.pump();
      expect(find.text('This browser'), findsNothing);
      signedIn = false;
      pending = Completer<void>();
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await t.pump();
      expect(find.text('This browser'), findsNothing);
      pending!.complete();
      await t.pumpAndSettle();
      expect(find.text('Send code'), findsOneWidget);
      expect(reads, 2);
    },
  );
  testWidgets(
    'leaving to read an SMS preserves the challenge but clears digits',
    (t) async {
      await start(t);
      await submit(t, phone);
      await t.enterText(find.byType(TextField), code);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await t.pump();
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await t.pumpAndSettle();
      expect(find.text('Verify code'), findsOneWidget);
      expect(
        t.widget<TextField>(find.byType(TextField)).controller!.text,
        isEmpty,
      );
      await submit(t, code);
      expect(find.text('This browser'), findsOneWidget);
    },
  );
  testWidgets(
    'failed sign-out is visible and cannot pretend to clear the cookie',
    (t) async {
      signedIn = denyLogout = true;
      await start(t);
      await tap(t, 'Sign out');
      expect(find.text('Send code'), findsNothing);
      expect(find.text('Sign-out could not be confirmed.'), findsOneWidget);
      denyLogout = false;
      await tap(t, 'Sign out');
      expect(find.text('Send code'), findsOneWidget);
    },
  );

  testWidgets(
    'visible timestamps include seconds and failed removal never disappears',
    (t) async {
      signedIn = denyRevoke = true;
      await start(t);
      expect(find.textContaining('00:12:00'), findsOneWidget);
      await tap(t, 'Revoke access');
      await tap(t, 'Confirm');
      expect(
        find.text('Access removal could not be confirmed.'),
        findsOneWidget,
      );
      expect(find.text('Revoke access'), findsOneWidget);
      expect(posted.length, 1);
    },
  );
  testWidgets('refresh purges a session revoked elsewhere', (t) async {
    signedIn = true;
    await start(t);
    signedIn = false;
    await t.tap(find.byTooltip('Refresh devices'));
    await t.pumpAndSettle();
    expect(find.text('Send code'), findsOneWidget);
    expect(posted, isEmpty);
  });
}
