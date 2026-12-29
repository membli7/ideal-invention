import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_session.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/pin_lock.dart';
import 'package:ideal_invention/features/catalog/product_query.dart';

import 'package:ideal_invention/features/catalog/product_write.dart';

import 'package:ideal_invention/features/purchases/stock_page.dart';

import 'support/restart.dart';
import 'support/session_round_trip.dart';

void main() {
  final messenger =
      TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger;
  const channel = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final store = <String, String>{};
  final posts = <http.Request>[];
  final challenge = LoginChallenge('07' + '0' * 8);
  final code = '1' * 6;
  final pin = '3' * 6;
  late AndroidSession session;
  late Future<http.Response> Function(http.Request) reply;
  void Function()? readingPair, bootstrap;
  bool rejectWrite = false;
  http.Response pair(String access, String refresh) => http.Response(
    jsonEncode({'access': access * 43, 'refresh': refresh * 43}),
    200,
    headers: {'content-type': 'application/json'},
  );
  AndroidSession fresh() => AndroidSession(
    AndroidAuthApi(
      Uri.parse('https://shop.example.test'),
      MockClient((r) async {
        if (r.method == 'GET' && r.url.path == '/shops') return reply(r);
        if (r.method == 'GET' &&
            r.url.path ==
                '/shops/12345678-1234-4234-8234-123456789abc/products')
          return reply(r);
        if (r.method == 'GET' &&
            r.url.path == '/shops/12345678-1234-4234-8234-123456789abc/stock') {
          return reply(r);
        }
        if (r.method == 'GET') bootstrap?.call();
        if (r.method == 'GET')
          return http.Response(
            '',
            204,
            headers: {'set-cookie': 'csrftoken=${'z' * 32}; Secure; Path=/'},
          );
        posts.add(r);
        return reply(r);
      }),
    ),
  );

  setUp(() {
    readingPair = null;
    bootstrap = null;
    store.clear();
    posts.clear();
    rejectWrite = false;
    messenger.setMockMethodCallHandler(channel, (call) async {
      final args = call.arguments as Map;
      final key = args['key'] as String;
      switch (call.method) {
        case 'containsKey':
          return store.containsKey(key);
        case 'read':
          if (key == 'tokens') readingPair?.call();
          return store[key];
        case 'write':
          if (key == 'tokens' && rejectWrite)
            throw PlatformException(code: 'failed');
          store[key] = args['value'] as String;
          return null;
        case 'delete':
          store.remove(key);
          return null;
        default:
          fail('Unexpected operation');
      }
    });
    reply = (r) async => switch (r.url.path) {
      '/auth/otp/request' => http.Response('', 202),
      '/auth/android/verify' => pair('a', 'b'),
      '/auth/android/refresh' => pair('c', 'd'),
      '/auth/android/logout' => http.Response('', 204),
      _ => fail('unexpected route'),
    };
    session = fresh();
  });
  tearDown(() => messenger.setMockMethodCallHandler(channel, null));
  Future<void> start() async {
    await session.request(challenge);
    await session.verify(challenge, code);
    expect(store, isEmpty);
    expect(session.isOpen, isFalse);
  }

  Future<void> login() async {
    await start();
    expect(await session.enroll(pin), PinResult.open);
    expect(session.isOpen, isTrue);
  }

  test(
    'PIN lock at CSRF bootstrap cancels product write before POST',
    () async {
      final write = ProductWrite.save(
        '12345678-1234-4234-8234-123456789abc',
        nameEn: 'Milk',
        nameSw: 'Maziwa',
        unit: 'L',
        barcode: '',
        price: '1',
        reorder: '0',
      );
      await expectLater(
        session.writeProduct(write),
        throwsA(isA<AuthFailure>()),
      );
      await login();
      final before = posts.length;
      bootstrap = session.lock;
      await expectLater(
        session.writeProduct(write),
        throwsA(isA<AuthFailure>()),
      );
      expect(posts, hasLength(before));
    },
  );

  test('locking at CSRF bootstrap stops CSV upload', () async {
    const shop = '12345678-1234-4234-8234-123456789abc';
    await login();
    final before = posts.length;
    bootstrap = session.lock;
    await expectLater(
      session.imports.preview(shop, utf8.encode('abc')),
      throwsA(isA<AuthFailure>()),
    );
    expect(posts, hasLength(before));
  });

  test(
    'shop reads require an open PIN and discard replies after locking',
    () async {
      final failure = throwsA(isA<AuthFailure>());
      await expectLater(session.shops(null), failure);
      await login();
      final started = Completer<void>();
      final response = Completer<http.Response>();
      reply = (r) {
        expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
        started.complete();
        return response.future;
      };
      final reading = session.shops(null);
      await started.future;
      session.lock();
      response.complete(
        http.Response(
          jsonEncode({'shops': [], 'next': null}),
          200,
          headers: {'content-type': 'application/json'},
        ),
      );
      await expectLater(reading, failure);
      await expectLater(session.shops(null), failure);
    },
  );

  test('interruption during access lookup sends no shop request', () async {
    await login();
    readingPair = session.lock;
    reply = (_) async => fail('unexpected request');
    await expectLater(session.shops(null), throwsA(isA<AuthFailure>()));
  });

  test(
    'stock reads require an open PIN and discard replies after locking',
    () async {
      final failure = throwsA(isA<AuthFailure>());
      await expectLater(
        session.stock(
          const StockQuery('12345678-1234-4234-8234-123456789abc', owner: true),
        ),
        failure,
      );
      await login();
      final started = Completer<void>();
      final response = Completer<http.Response>();
      reply = (r) {
        expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
        started.complete();
        return response.future;
      };
      final reading = session.stock(
        const StockQuery('12345678-1234-4234-8234-123456789abc', owner: true),
      );
      await started.future;
      session.lock();
      response.complete(
        http.Response(
          jsonEncode({'stock': [], 'next': null}),
          200,
          headers: {'content-type': 'application/json'},
        ),
      );
      await expectLater(reading, failure);
      await expectLater(
        session.stock(
          const StockQuery('12345678-1234-4234-8234-123456789abc', owner: true),
        ),
        failure,
      );
    },
  );

  test(
    'product reads require an open PIN and discard replies after locking',
    () async {
      final failure = throwsA(isA<AuthFailure>());
      await expectLater(
        session.products(
          const ProductQuery('12345678-1234-4234-8234-123456789abc'),
        ),
        failure,
      );
      await login();
      final started = Completer<void>();
      final response = Completer<http.Response>();
      reply = (r) {
        expect(r.headers['authorization'], 'Bearer ${'a' * 43}');
        started.complete();
        return response.future;
      };
      final reading = session.products(
        const ProductQuery('12345678-1234-4234-8234-123456789abc'),
      );
      await started.future;
      session.lock();
      response.complete(
        http.Response(
          jsonEncode({'products': [], 'next': null}),
          200,
          headers: {'content-type': 'application/json'},
        ),
      );
      await expectLater(reading, failure);
      await expectLater(
        session.products(
          const ProductQuery('12345678-1234-4234-8234-123456789abc'),
        ),
        failure,
      );
    },
  );

  test('interruption during access lookup sends no product request', () async {
    await login();
    readingPair = session.lock;
    reply = (_) async => fail('unexpected request');
    await expectLater(
      session.products(
        const ProductQuery('12345678-1234-4234-8234-123456789abc'),
      ),
      throwsA(isA<AuthFailure>()),
    );
  });

  test(
    'restart proof requires the original records and a spent guess',
    () async {
      await prepareRestart();
      final saved = Map.of(store);
      store.clear();
      await expectLater(verifyRestart(), throwsStateError);
      store.addAll(saved);
      store['local_pin_v1'] = 'corrupt';
      await expectLater(verifyRestart(), throwsStateError);
      store['local_pin_v1'] = jsonEncode({'remaining': 5});
      await expectLater(verifyRestart(), throwsStateError);
      store.addAll(saved);
      await expectLater(prepareRestart(), throwsStateError);
      expect(store, saved);
      await verifyRestart();
      expect(store, isEmpty);
      expect(posts, isEmpty);
    },
  );

  test('restart check leaves unrelated records intact', () async {
    await login();
    final saved = Map.of(store);
    await expectLater(verifyRestart(), throwsStateError);
    expect(store, saved);
  });

  test('Android session integration contract', sessionRoundTrip);
  test('integration check refuses existing records before cleanup', () async {
    for (final key in ['tokens', 'local_pin_v1']) {
      store[key] = 'existing';
      await expectLater(sessionRoundTrip(), throwsStateError);
      expect(store.remove(key), 'existing');
      expect(posts, isEmpty);
    }
  });

  test('only a verified challenge and new PIN can commit the pair', () async {
    expect(await session.enroll(pin), PinResult.unavailable);
    await login();
    expect((await const AndroidVault().read())!.access, 'a' * 43);
    expect(posts.length, 2);
    session.lock();
    expect(session.isOpen, isFalse);
    await expectLater(session.refresh(), throwsA(isA<AuthFailure>()));
    expect(posts.length, 2);
    final restored = fresh();
    expect(await restored.unlock(code), PinResult.invalid);
    expect(await restored.unlock(pin), PinResult.open);
    expect(restored.isOpen, isTrue);
  });

  test('existing session cannot be replaced by a different login', () async {
    await login();
    final before = Map.of(store);
    await expectLater(
      fresh().verify(challenge, code),
      throwsA(isA<AuthFailure>()),
    );
    expect(store, before);
    expect(posts.length, 2);
  });

  test('an interrupted proof cannot grant enrollment', () async {
    final pending = Completer<http.Response>();
    final started = Completer<void>();
    reply = (r) {
      started.complete();
      return pending.future;
    };
    final verification = session.verify(challenge, code);
    await started.future;
    session.lock();
    pending.complete(pair('a', 'b'));
    await expectLater(verification, throwsA(isA<AuthFailure>()));
    expect(await session.enroll(pin), PinResult.unavailable);
    expect(store, isEmpty);
  });

  test('backgrounding before enrollment discards the grant', () async {
    await start();
    session.lock();
    expect(await session.enroll(pin), PinResult.unavailable);
    expect(store, isEmpty);
  });

  test('failed token storage cleans up enrollment without opening', () async {
    await start();
    rejectWrite = true;
    expect(await session.enroll(pin), PinResult.unavailable);
    expect(store, isEmpty);
    expect(session.isOpen, isFalse);
  });

  test('overlapping refresh cannot replay or expose the old pair', () async {
    await login();
    final pending = Completer<http.Response>();
    final started = Completer<void>();
    reply = (r) {
      started.complete();
      return pending.future;
    };
    final rotation = session.refresh();
    await started.future;
    expect(store.containsKey('tokens'), isFalse);
    await expectLater(session.refresh(), throwsA(isA<AuthFailure>()));
    pending.complete(pair('c', 'd'));
    await rotation;
    expect((await const AndroidVault().read())!.access, 'c' * 43);
    expect(posts.length, 3);
  });

  test('ambiguous refresh requires fresh login even after restart', () async {
    await login();
    reply = (r) async => throw TimeoutException('offline');
    await expectLater(session.refresh(), throwsA(isA<AuthFailure>()));
    expect(session.isOpen, isFalse);
    expect(store, isEmpty);
    expect(await fresh().unlock(pin), PinResult.unavailable);
  });

  test(
    'logout locks right away then revokes the replacement after a race',
    () async {
      await login();
      final pending = Completer<http.Response>();
      final started = Completer<void>();
      reply = (r) async {
        if (r.url.path.endsWith('/logout')) return http.Response('', 204);
        started.complete();
        return pending.future;
      };
      final rotation = session.refresh();
      await started.future;
      final logout = session.logout();
      expect(session.isOpen, isFalse);
      pending.complete(pair('c', 'd'));
      await rotation;
      expect(await logout, isTrue);
      expect(posts.last.headers['authorization'], 'Bearer ${'c' * 43}');
      expect(store, isEmpty);
    },
  );

  test(
    'offline logout clears locally and reports unconfirmed revocation',
    () async {
      await login();
      reply = (r) async => throw TimeoutException('offline');
      expect(await session.logout(), isFalse);
      expect(store, isEmpty);
      expect(session.isOpen, isFalse);
    },
  );

  test(
    'returning user remains locked until a complete pair has been read',
    () async {
      await login();
      session.lock();
      store['tokens'] = 'corrupt';
      bool? openDuringRead;
      readingPair = () => openDuringRead = session.isOpen;
      expect(await session.unlock(pin), PinResult.unavailable);
      expect(session.isOpen, isFalse);
      expect(openDuringRead, isFalse);
    },
  );

  test(
    'a leftover verifier alone cannot unlock, fresh OTP can replace it',
    () async {
      await login();
      session.lock();
      store.remove('tokens');
      session = fresh();
      expect(await session.unlock(pin), PinResult.unavailable);
      expect(store.containsKey('local_pin_v1'), isTrue);
      await login();
      expect(session.isOpen, isTrue);
    },
  );
}
