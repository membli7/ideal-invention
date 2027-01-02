import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/main.dart';
import 'package:material_ui/material_ui.dart';

import 'support/purchases.dart';
import 'support/csv.dart';
import 'support/jpeg.dart';
import 'support/products.dart';

void main() {
  const channel = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final store = <String, String>{};
  final requests = <http.Request>[];
  final phone = '07' + '0' * 8;
  final code = '1' * 6;
  final pin = '3' * 6;
  final field = find.byType(TextField);
  final button = find.byType(FilledButton);
  int sendStatus = 202;
  int shopReads = 0;
  int logoutStatus = 204;
  bool failDelete = false;
  Completer<void>? failedSave;
  Completer<void>? pending;
  Future<void> start(
    WidgetTester t,
    String locale, {
    String origin = 'https://shop.example.test',
  }) async {
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      final args = call.arguments as Map;
      final key = args['key'] as String;
      switch (call.method) {
        case 'containsKey':
          return store.containsKey(key);
        case 'read':
          return store[key];
        case 'write':
          store[key] = args['value'] as String;
          // The plugin may fail after a write reached storage.
          if (failedSave != null && key == 'tokens') {
            await failedSave!.future;
            throw PlatformException(code: 'failed');
          }
          return null;
        case 'delete':
          if (failDelete) throw PlatformException(code: 'failed');
          store.remove(key);
          return null;
        default:
          fail('unexpected storage operation');
      }
    });
    addTearDown(
      () => t.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        channel,
        null,
      ),
    );
    await t.pumpWidget(
      ShopApp(
        locale: Locale(locale),
        androidOrigin: origin,
        clientFactory: () => MockClient((r) async {
          expect(r.url.origin, 'https://shop.example.test');
          if (r.url.path.endsWith('/stock') ||
              r.url.path.endsWith('/purchase-history')) {
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            expect(r.method, 'GET');
            return r.url.path.endsWith('/stock')
                ? purchaseReply({'stock': [], 'next': null})
                : historyReply('open');
          }
          if (r.url.path ==
              '/shops/12345678-1234-4234-8234-123456789abc/products/12345678-1234-4234-8234-123456789abc/photo') {
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            if (r.method == 'GET') return http.Response('', 404);
            requests.add(r);
            return http.Response(
              jsonEncode({
                'id': '12345678-1234-4234-8234-123456789abc',
                'version': 2,
              }),
              201,
              headers: {'content-type': 'application/json'},
            );
          }
          if (r.url.path.startsWith(
            '/shops/12345678-1234-4234-8234-123456789abc/products/import/',
          )) {
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            requests.add(r);
            return respondToImport(r);
          }
          if (r.url.path ==
              '/shops/12345678-1234-4234-8234-123456789abc/products') {
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            return productList(owner: true, hint: '1');
          }
          if (r.url.path.startsWith(
            '/shops/12345678-1234-4234-8234-123456789abc/sales/receipts/',
          )) {
            expect(r.method, 'GET');
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            final posted = jsonDecode(requests.last.body);
            expect(r.url.pathSegments.last, posted['request_id']);
            return http.Response(
              jsonEncode({
                'id': posted['request_id'],
                'sold_at': '2026-12-31T16:48:45+00:00',
                'kind': 'items',
                'cash_cents': '4590',
                'mpesa_cents': '0',
                'total_cents': '4590',
                'lines': [
                  {
                    ...posted['lines'].single as Map,
                    'name_en': 'Milk',
                    'name_sw': 'Maziwa',
                    'unit_price_cents': '4590',
                    'revenue_cents': '4590',
                  },
                ],
              }),
              200,
              headers: {'content-type': 'application/json'},
            );
          }
          if (r.url.path ==
              '/shops/12345678-1234-4234-8234-123456789abc/customers') {
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            return http.Response(
              jsonEncode({
                'customers': [
                  {
                    'id': '22345678-1234-4234-8234-123456789abc',
                    'label': 'Private B',
                  },
                ],
                'next': null,
              }),
              200,
              headers: {'content-type': 'application/json'},
            );
          }
          if (r.url.path == '/shops') {
            expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
            shopReads++;
            return http.Response(
              jsonEncode({
                'shops': [
                  {
                    'id': '12345678-1234-4234-8234-123456789abc',
                    'name': 'Duka',
                  },
                ],
                'next': null,
              }),
              200,
              headers: {'content-type': 'application/json'},
            );
          }
          if (r.method == 'GET')
            return http.Response(
              '',
              204,
              headers: {'set-cookie': 'csrftoken=${'z' * 32}; Secure; Path=/'},
            );
          requests.add(r);
          switch (r.url.path) {
            case '/shops/12345678-1234-4234-8234-123456789abc/sales/returns':
              expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
              expect(r.headers['x-csrftoken'], 'z' * 32);
              expect(r.method, 'POST');
              final data = jsonDecode(r.body);
              expect(data['disposition'], 'discarded');
              expect(data['cash_cents'], '2295');
              expect(data['mpesa_cents'], '0');
              expect(data['quantity_thousandths'], '500');
              return http.Response(
                jsonEncode({'id': data['request_id']}),
                201,
                headers: {'content-type': 'application/json'},
              );
            case '/shops/12345678-1234-4234-8234-123456789abc/sales/items':
              expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
              expect(r.headers['x-csrftoken'], 'z' * 32);
              expect(r.method, 'POST');
              final data = jsonDecode(r.body);
              expect(data['cash_cents'], '4590');
              expect(data['mpesa_cents'], '0');
              expect(data['lines'].single['quantity_thousandths'], '1000');
              return http.Response(
                jsonEncode({'id': data['request_id']}),
                201,
                headers: {'content-type': 'application/json'},
              );
            case '/shops/12345678-1234-4234-8234-123456789abc/sales/amount':
              expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
              expect(r.headers['x-csrftoken'], 'z' * 32);
              expect(r.method, 'POST');
              final data = jsonDecode(r.body);
              expect(data['cash_cents'], '3025');
              expect(data['mpesa_cents'], '0');
              return http.Response(
                jsonEncode({'id': data['request_id']}),
                201,
                headers: {'content-type': 'application/json'},
              );
            case '/auth/otp/request':
              return http.Response('untrusted', sendStatus);
            case '/auth/android/verify':
              await pending?.future;
              if (jsonDecode(r.body)['code'] != code)
                return http.Response('untrusted', 403);
              return http.Response(
                jsonEncode({'access': 'a' * 43, 'refresh': 'b' * 43}),
                200,
                headers: {'content-type': 'application/json'},
              );
            case '/auth/android/logout':
              return http.Response('', logoutStatus);
            default:
              fail('unexpected path');
          }
        }),
      ),
    );
    await t.pumpAndSettle();
  }

  Future<void> submit(WidgetTester t, String value) async {
    await t.enterText(field, value);
    await t.pump();
    await t.ensureVisible(button);
    await t.tap(button);
    await t.pumpAndSettle();
  }

  Future<void> resume(WidgetTester t) async {
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await t.pump();
    expect(find.byType(ShopHome), findsNothing);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
  }

  setUp(() {
    pending = null;
    sendStatus = 202;
    logoutStatus = 204;
    failDelete = false;
    failedSave = null;
    store.clear();
    requests.clear();
    shopReads = 0;
  });
  for (final sw in [false, true]) {
    testWidgets('sign-in, proof and interrupted PIN setup sw=$sw', (t) async {
      await start(t, sw ? 'sw' : 'en');
      final send = sw ? 'Tuma msimbo' : 'Send code';
      expect(find.text(send), findsOneWidget);
      await submit(t, '123');
      expect(requests, isEmpty);
      await submit(t, phone);
      expect(
        find.text(sw ? 'Thibitisha msimbo' : 'Verify code'),
        findsOneWidget,
      );
      expect(t.widget<TextField>(field).obscureText, isTrue);
      await t.enterText(field, code);
      await resume(t);
      expect(t.widget<TextField>(field).controller!.text, isEmpty);
      await submit(t, '2' * 6);
      expect(find.textContaining('untrusted'), findsNothing);
      expect(find.byType(ShopHome), findsNothing);
      await submit(t, code);
      expect(
        jsonDecode(requests.last.body)['request_id'],
        jsonDecode(requests.first.body)['request_id'],
      );
      expect(
        find.text(sw ? 'Weka PIN ya tarakimu sita' : 'Create a six-digit PIN'),
        findsOneWidget,
      );
      expect(store, isEmpty);
      await submit(t, pin);
      await resume(t);
      expect(find.text(send), findsOneWidget);
      expect(store, isEmpty);
    });
  }
  testWidgets('failed send retries the same ID, user can request a new one', (
    t,
  ) async {
    sendStatus = 503;
    await start(t, 'en');
    await submit(t, phone);
    expect(find.textContaining('untrusted'), findsNothing);
    sendStatus = 202;
    await submit(t, phone);
    expect(requests.last.body, requests.first.body);
    await t.tap(find.text('Change number or get a new code'));
    await t.pumpAndSettle();
    await submit(t, phone);
    expect(requests.last.body, isNot(requests.first.body));
  });
  testWidgets('late verification cannot enroll after leaving the app', (
    t,
  ) async {
    await start(t, 'en');
    await submit(t, phone);
    pending = Completer<void>();
    await t.enterText(field, code);
    await t.pump();
    await t.tap(button);
    await t.pump();
    expect(requests.length, 2);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    pending!.complete();
    await t.pump();
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
    expect(find.text('Create a six-digit PIN'), findsNothing);
    expect(store, isEmpty);
  });
  testWidgets('insecure configuration stays closed', (t) async {
    await start(t, 'en', origin: 'http://shop.example.test');
    expect(field, findsNothing);
    expect(requests, isEmpty);
    expect(find.byType(ShopHome), findsNothing);
  });
  testWidgets('a rapid app switch clears pending code without a frame', (
    t,
  ) async {
    await start(t, 'en');
    await submit(t, phone);
    await t.enterText(field, code);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
    expect(t.widget<TextField>(field).controller!.text, isEmpty);
  });

  Future<void> authorize(WidgetTester t) async {
    await t.enterText(field, pin);
    await t.pump();
    await t.tap(button);
    await t.pump();
    for (int i = 0; i < 100 && find.byType(ShopHome).evaluate().isEmpty; i++) {
      await t.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 50)),
      );
      await t.pump(const Duration(milliseconds: 50));
    }
    expect(find.byType(ShopHome), findsOneWidget);
    expect(store, contains('tokens'));
  }

  testWidgets(
    'switch language during PIN enrollment without restarting login',
    (t) async {
      await start(t, 'en');
      await submit(t, phone);
      await submit(t, code);
      await submit(t, pin);
      expect(find.text('Confirm your PIN'), findsOneWidget);
      await t.tap(find.text('Kiswahili'));
      await t.pumpAndSettle();
      expect(find.text('Thibitisha PIN yako'), findsOneWidget);
      expect(t.widget<TextField>(field).obscureText, isTrue);
      expect(store, isEmpty);
      expect(requests, hasLength(2));
      expect(find.byType(ShopHome), findsNothing);
      await authorize(t);
      expect(requests, hasLength(2));
    },
  );

  testWidgets('only show shops after PIN and hide on lock', (t) async {
    await start(t, 'sw');
    await submit(t, phone);
    await submit(t, code);
    await submit(t, pin);
    expect(find.text('Maduka'), findsNothing);
    await authorize(t);
    expect(shopReads, 0);
    await t.tap(find.text('Maduka'));
    await t.pumpAndSettle();
    expect(shopReads, 1);
    expect(find.text('Duka'), findsOneWidget);
    await t.tap(find.text('Duka'));
    await t.pumpAndSettle();
    expect(find.text('Maziwa'), findsOneWidget);
    await resume(t);
    expect(find.text('Maziwa'), findsNothing);
    expect(find.text('Duka'), findsNothing);
    expect(field, findsOneWidget);
  });

  testWidgets(
    'system picker return requires PIN then explicit preview and confirmation',
    (t) async {
      await start(t, 'en');
      await submit(t, phone);
      await submit(t, code);
      await submit(t, pin);
      await authorize(t);
      Future<void> tap(String title) async {
        await t.ensureVisible(find.text(title));
        await t.pumpAndSettle();
        await t.tap(find.text(title));
        await t.pumpAndSettle();
      }

      final picked = Completer<Uint8List?>();
      fakePicker(t, select: () => picked.future);
      await tap('Shops');
      await tap('Duka');
      await tap('Import CSV');
      final before = requests.length;
      await t.tap(find.text('Choose CSV'));
      await t.pump();
      await resume(t);
      picked.complete(utf8.encode(csvFile));
      await t.pumpAndSettle();
      expect(field, findsOneWidget);
      expect(find.text('Preview'), findsNothing);
      await authorize(t);
      await tap('Shops');
      await tap('Duka');
      expect(requests.length, before);
      await tap('Preview');
      expect(find.textContaining('Rice'), findsOneWidget);
      await tap('Confirm');
      expect(requests.length, before + 2);
      expect(find.text('Milk'), findsOneWidget);
    },
  );

  testWidgets(
    'photo survives picker lock but upload requires fresh PIN and explicit save',
    (t) async {
      await start(t, 'en');
      await submit(t, phone);
      await submit(t, code);
      await submit(t, pin);
      await authorize(t);
      Future<void> tap(String label) async {
        await t.ensureVisible(find.text(label));
        await t.pumpAndSettle();
        await t.tap(find.text(label));
        await t.pumpAndSettle();
      }

      const photo = MethodChannel('ke.shop.ideal_invention/photo');
      final wait = Completer<Uint8List>();
      final messenger = t.binding.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(photo, (_) => wait.future);
      addTearDown(() => messenger.setMockMethodCallHandler(photo, null));
      await tap('Shops');
      await tap('Duka');
      await tap('Product photo');
      final before = requests.length;
      await t.ensureVisible(find.text('Choose photo'));
      await t.tap(find.text('Choose photo'));
      await t.pump();
      await resume(t);
      wait.complete(markedJpeg());
      await t.pumpAndSettle();
      expect(find.text('Save photo'), findsNothing);
      await authorize(t);
      await tap('Shops');
      await tap('Duka');
      expect(requests, hasLength(before));
      await tap('Save photo');
      expect(requests, hasLength(before + 1));
      expect(requests.last.bodyBytes, markedJpeg());
      expect(find.text('Milk'), findsOneWidget);
      expect(find.text('Save photo'), findsNothing);
    },
  );
  for (final sw in [true, false]) {
    for (final items in [false, true]) {
      testWidgets('lock removes credit choice sw=$sw items=$items', (t) async {
        await start(t, sw ? 'sw' : 'en');
        await submit(t, phone);
        await submit(t, code);
        await submit(t, pin);
        await authorize(t);
        for (final title in [
          sw ? 'Maduka' : 'Shops',
          'Duka',
          sw ? 'Mauzo ya haraka' : 'Quick sale',
          if (items) ...[
            sw ? 'Chagua bidhaa' : 'Choose items',
            sw ? 'Maziwa' : 'Milk',
            sw ? 'Ongeza' : 'Add',
            sw ? 'Malipo' : 'Checkout',
          ],
          sw ? 'Mkopo' : 'Credit',
          'Private B',
        ]) {
          final target = find.text(title);
          await t.ensureVisible(target);
          await t.pump();
          await t.tap(target);
          await t.pumpAndSettle();
        }
        expect(find.textContaining('Private B'), findsWidgets);
        await resume(t);
        expect(find.textContaining('Private B'), findsNothing);
        await authorize(t);
        expect(find.textContaining('Private B'), findsNothing);
      });
    }
    for (final returning in ['none', 'editing', 'discarded', 'reopened']) {
      testWidgets('lock removes item receipt sw=$sw returning=$returning', (
        t,
      ) async {
        await start(t, sw ? 'sw' : 'en');
        await submit(t, phone);
        await submit(t, code);
        await submit(t, pin);
        await authorize(t);
        for (final title in [
          sw ? 'Maduka' : 'Shops',
          'Duka',
          sw ? 'Mauzo ya haraka' : 'Quick sale',
          sw ? 'Chagua bidhaa' : 'Choose items',
          sw ? 'Maziwa' : 'Milk',
          sw ? 'Ongeza' : 'Add',
          sw ? 'Malipo' : 'Checkout',
        ]) {
          final target = find.text(title);
          await t.ensureVisible(target);
          await t.pump();
          await t.tap(target);
          await t.pumpAndSettle();
        }

        await t.pumpAndSettle();
        final save = find.text(sw ? 'Hifadhi mauzo' : 'Record sale');
        await t.ensureVisible(save);
        await t.pump();
        await t.tap(save);
        await t.pumpAndSettle();
        expect(find.text('KES 45.90'), findsOneWidget);
        final id = jsonDecode(requests.last.body)['request_id'] as String;
        expect(find.text(id), findsOneWidget);
        if (returning == 'reopened') {
          for (final label in [
            sw ? 'Mauzo mapya' : 'New sale',
            sw ? 'Tafuta risiti' : 'Find receipt',
          ]) {
            final button = find.text(label);
            await t.ensureVisible(button);
            await t.pumpAndSettle();
            await t.tap(button);
            await t.pumpAndSettle();
          }
          await t.enterText(find.byType(TextField), id);
          await t.pumpAndSettle();
        }
        final read = find.text(sw ? 'Angalia risiti' : 'View receipt');
        await t.ensureVisible(read);
        await t.pump();
        await t.tap(read);
        await t.pumpAndSettle();
        expect(find.textContaining('19:48:45'), findsOneWidget);
        expect(find.text(sw ? 'Maziwa' : 'Milk'), findsOneWidget);
        final action = sw ? 'Rudisha bidhaa' : 'Return item';
        if (returning != 'none') {
          final button = find.text(action);
          await t.ensureVisible(button);
          await t.pump();
          await t.tap(button);
          await t.pumpAndSettle();
          await t.enterText(find.byType(TextField).first, '0.125');
          expect(
            find.text(sw ? 'Haiwezi kuuzwa tena' : 'Cannot be resold'),
            findsOneWidget,
          );
          expect(find.text('0.125'), findsOneWidget);
          if (returning == 'discarded') {
            await t.enterText(find.byType(TextField).first, '0.5');
            await t.enterText(find.byType(TextField).at(1), '22.95');
            await t.enterText(find.byType(TextField).last, '0');
            await t.pumpAndSettle();
            for (final label in [
              sw ? 'Haiwezi kuuzwa tena' : 'Cannot be resold',
              sw ? 'Hifadhi bidhaa iliyorudishwa' : 'Record return',
            ]) {
              final target = find.text(label);
              await t.ensureVisible(target);
              await t.pump();
              await t.tap(target);
              await t.pumpAndSettle();
            }
            expect(
              find.text(
                sw ? 'Bidhaa iliyorudishwa imehifadhiwa' : 'Return recorded',
              ),
              findsOneWidget,
            );
            expect(find.textContaining('KES 22.95'), findsOneWidget);
            expect(jsonDecode(requests.last.body)['sale_id'], id);
          }
        }
        await resume(t);
        expect(find.text(action), findsNothing);
        expect(find.textContaining('22.95'), findsNothing);
        expect(find.text('0.125'), findsNothing);
        expect(find.textContaining('19:48:45'), findsNothing);

        expect(find.text(id), findsNothing);
        expect(find.textContaining('45.90'), findsNothing);
        await authorize(t);
        expect(find.text(id), findsNothing);
        expect(find.textContaining('45.90'), findsNothing);
      });
    }
    testWidgets('lock removes amount receipt sw=$sw', (t) async {
      await start(t, sw ? 'sw' : 'en');
      await submit(t, phone);
      await submit(t, code);
      await submit(t, pin);
      await authorize(t);
      for (final title in [
        sw ? 'Maduka' : 'Shops',
        'Duka',
        sw ? 'Mauzo ya haraka' : 'Quick sale',
      ]) {
        final target = find.text(title);
        await t.ensureVisible(target);
        await t.pump();
        await t.tap(target);
        await t.pumpAndSettle();
      }
      await t.enterText(find.byType(TextField), '30.25');
      await t.pumpAndSettle();
      final save = find.text(sw ? 'Hifadhi mauzo' : 'Record sale');
      await t.ensureVisible(save);
      await t.pump();
      await t.tap(save);
      await t.pumpAndSettle();
      expect(find.text('KES 30.25'), findsOneWidget);
      final id = jsonDecode(requests.last.body)['request_id'] as String;
      expect(find.text(id), findsOneWidget);
      await resume(t);
      expect(find.text(id), findsNothing);
      expect(find.textContaining('30.25'), findsNothing);
      await authorize(t);
      expect(find.text(id), findsNothing);
      expect(find.textContaining('30.25'), findsNothing);
    });
    testWidgets('background lock clears owner purchase history sw=$sw', (
      t,
    ) async {
      await start(t, sw ? 'sw' : 'en');
      await submit(t, phone);
      await submit(t, code);
      await submit(t, pin);
      await authorize(t);
      for (final title in [
        sw ? 'Maduka' : 'Shops',
        'Duka',
        sw ? 'Bidhaa zilizopo' : 'Stock',
        sw ? 'Ununuzi uliopita' : 'Purchase history',
      ]) {
        final target = find.text(title);
        await t.ensureVisible(target);
        await t.pump();
        expect(target.hitTestable(), findsOneWidget);
        await t.tap(target);
        await t.pumpAndSettle();
      }
      expect(find.text('KES 1.21'), findsOneWidget);
      expect(find.text('Tea farm'), findsOneWidget);
      await resume(t);
      expect(find.text('Tea farm'), findsNothing);
      expect(find.textContaining('KES'), findsNothing);
      expect(field, findsOneWidget);
      await authorize(t);
      expect(find.text('Tea farm'), findsNothing);
      expect(find.textContaining('KES'), findsNothing);
    });
  }
  testWidgets('background lock drops a product edit draft', (t) async {
    await start(t, 'en');
    await submit(t, phone);
    await submit(t, code);
    await submit(t, pin);
    await authorize(t);
    for (final title in ['Shops', 'Duka', 'Edit']) {
      await t.ensureVisible(find.text(title));
      await t.pump();
      expect(find.text(title).hitTestable(), findsOneWidget);
      await t.tap(find.text(title));
      await t.pumpAndSettle();
    }
    expect(find.text('English name'), findsOneWidget);
    expect(t.widget<TextField>(field.first).controller!.text, 'Milk');
    await t.enterText(find.byType(TextField).first, 'Local draft');
    expect(t.widget<TextField>(field.first).controller!.text, 'Local draft');
    await resume(t);
    expect(find.text('Local draft'), findsNothing);
    expect(find.text('Milk'), findsNothing);
    expect(field, findsOneWidget);
  });

  for (final interrupt in [false, true]) {
    testWidgets(
      'incomplete enrollment cleanup can be retried, pause=$interrupt',
      (t) async {
        await start(t, 'en');
        await submit(t, phone);
        await submit(t, code);
        await submit(t, pin);
        failedSave = Completer<void>();
        failDelete = true;
        await t.enterText(field, pin);
        await t.pump();
        await t.tap(button);
        await t.pump();
        for (var i = 0; i < 100 && store.length < 2; i++) {
          await t.runAsync(
            () => Future<void>.delayed(const Duration(milliseconds: 50)),
          );
          await t.pump(const Duration(milliseconds: 50));
        }
        await t.pump();
        expect(store.length, 2);
        if (interrupt) {
          t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
          await t.pump();
        }
        failedSave!.complete();
        await t.pumpAndSettle();
        if (interrupt) {
          t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
          await t.pumpAndSettle();
        }
        expect(find.byType(ShopHome), findsNothing);
        expect(field, findsNothing);
        expect(find.textContaining('Could not remove'), findsOneWidget);
        await resume(t);
        expect(field, findsNothing);
        failedSave = null;
        failDelete = false;
        await t.tap(find.text('Try again'));
        await t.pumpAndSettle();
        expect(store, isEmpty);
        expect(requests.last.url.path, '/auth/android/logout');
        expect(find.text('Send code'), findsOneWidget);
      },
    );
  }
  for (final outcome in ['confirmed', 'local', 'failed']) {
    testWidgets('enroll, relock, unlock and sign out with $outcome result', (
      t,
    ) async {
      await start(t, 'en');
      await submit(t, phone);
      await submit(t, code);
      await submit(t, pin);
      await authorize(t);
      await resume(t);
      expect(find.text('Enter your PIN'), findsOneWidget);
      await authorize(t);
      if (outcome == 'local') logoutStatus = 401;
      if (outcome == 'failed') failDelete = true;
      await t.tap(find.text('Sign out'));
      await t.pumpAndSettle();
      expect(find.byType(ShopHome), findsNothing);
      expect(requests.last.url.path, '/auth/android/logout');
      if (outcome == 'failed') {
        expect(find.textContaining('Could not remove'), findsOneWidget);
        expect(field, findsNothing);
        failDelete = false;
        await t.tap(find.text('Try again'));
        await t.pumpAndSettle();
      }
      expect(
        find.textContaining('Signed out on this phone'),
        outcome == 'local' ? findsOneWidget : findsNothing,
      );
      expect(store, isEmpty);
      expect(find.text('Send code'), findsOneWidget);
    });
  }
}
