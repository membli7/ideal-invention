import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/pin_lock.dart';

void main() {
  final messenger =
      TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger;
  const channel = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final store = <String, String>{};
  final pin = '0' * 5 + '1';
  final wrong = '9' * 6;
  final deleted = <String>[];
  var broken = false;
  void Function()? beforeWrite;
  setUp(() {
    store.clear();
    broken = false;
    beforeWrite = null;
    messenger.setMockMethodCallHandler(channel, (call) async {
      final args = call.arguments as Map;
      final key = args['key'] as String;
      if (broken) throw PlatformException(code: 'offline');
      switch (call.method) {
        case 'read':
          return store[key];
        case 'write':
          beforeWrite?.call();
          store[key] = args['value'] as String;
          return null;
        case 'delete':
          deleted.add(key);
          store.remove(key);
          return null;
        default:
          fail('Unexpected operation');
      }
    });
  });
  tearDown(() => messenger.setMockMethodCallHandler(channel, null));

  test(
    'fresh lock requires enrollment and validates six ASCII digits',
    () async {
      final lock = PinLock();
      expect(lock.isOpen, isFalse);
      expect(await lock.unlock(pin), PinResult.unavailable);
      for (final invalid in [
        '',
        '0' * 5,
        '0' * 7,
        '1' * 5 + 'x',
        '０' * 6,
        '1' * 5 + '\n',
      ]) {
        expect(await lock.enroll(invalid), PinResult.invalid);
      }
      expect(store, isEmpty);
      expect(await lock.enroll(pin), PinResult.open);
      expect(lock.isOpen, isTrue);
      final record = jsonDecode(store.values.single);
      expect(
        record['verifier'],
        startsWith(r'$argon2id$v=19$m=19456,t=2,p=1$'),
      );
      expect(record['remaining'], 5);
      expect(record.keys, unorderedEquals(['verifier', 'remaining']));
      lock.lock();
      expect(lock.isOpen, isFalse);
      expect(await lock.enroll(wrong), PinResult.unavailable);
      expect(await PinLock().unlock(pin), PinResult.open);
    },
  );

  test('cannot enroll over an unprotected stored session', () async {
    await const AndroidVault().save(AndroidTokens('a' * 43, 'b' * 43));
    expect(await PinLock().enroll(pin), PinResult.unavailable);
  });

  test(
    'five failed guesses survive restarts and require a fresh login',
    () async {
      await PinLock().enroll(pin);
      for (var i = 0; i < 5; i++) {
        final lock = PinLock();
        expect(
          await lock.unlock(wrong),
          i == 4 ? PinResult.exhausted : PinResult.invalid,
        );
        expect(lock.isOpen, isFalse);
      }
      expect(await PinLock().unlock(pin), PinResult.exhausted);
      expect(await PinLock().enroll(wrong), PinResult.unavailable);
    },
  );

  test(
    'success restores budget and relocking invalidates outstanding work',
    () async {
      final lock = PinLock();
      await lock.enroll(pin);
      lock.lock();
      expect(await lock.unlock(wrong), PinResult.invalid);
      expect(await lock.unlock(pin), PinResult.open);
      expect(jsonDecode(store.values.single)['remaining'], 5);
      lock.lock();
      final attempt = lock.unlock(pin);
      expect(await lock.unlock(pin), PinResult.busy);
      lock.lock();
      expect(await attempt, PinResult.cancelled);
      expect(lock.isOpen, isFalse);
    },
  );

  test('storage errors and malformed records fail closed', () async {
    final lock = PinLock();
    await lock.enroll(pin);
    lock.lock();
    broken = true;
    expect(await lock.unlock(pin), PinResult.unavailable);
    broken = false;
    final original = jsonDecode(store.values.single);
    for (final corrupt in [
      'bad',
      '{}',
      jsonEncode({...original, 'remaining': 6}),
      jsonEncode({...original, 'verifier': 'wrong'}),
    ]) {
      store[store.keys.single] = corrupt;
      expect(await lock.unlock(pin), PinResult.unavailable);
      expect(lock.isOpen, isFalse);
    }
  });

  test(
    'failed persistence and a lock during verification deny access',
    () async {
      final lock = PinLock();
      await lock.enroll(pin);
      lock.lock();
      beforeWrite = () => throw PlatformException(code: 'write_failed');
      expect(await lock.unlock(pin), PinResult.unavailable);
      expect(lock.isOpen, isFalse);
      beforeWrite = lock.lock;
      expect(await lock.unlock(pin), PinResult.cancelled);
      expect(lock.isOpen, isFalse);
      expect(jsonDecode(store.values.single)['remaining'], 4);
    },
  );

  test('enrollment creates a new salt each time on fresh storage', () async {
    await PinLock().enroll(pin);
    final first = store.values.single;
    store.clear();
    await PinLock().enroll(pin);
    expect(store.values.single, isNot(first));
  });

  test(
    'logout locks immediately and removes tokens before the verifier',
    () async {
      final lock = PinLock();
      await lock.enroll(pin);
      await const AndroidVault().save(AndroidTokens('a' * 43, 'b' * 43));
      final logout = lock.endSession();
      expect(lock.isOpen, isFalse);
      await logout;
      expect(store, isEmpty);
      expect(deleted, ['tokens', 'local_pin_v1']);
      expect(await lock.unlock(pin), PinResult.unavailable);
    },
  );

  test('logout cancels an outstanding unlock before clearing', () async {
    final lock = PinLock();
    await lock.enroll(pin);
    lock.lock();
    final attempt = lock.unlock(pin);
    final logout = lock.endSession();
    expect(await lock.unlock(pin), PinResult.busy);
    expect(await attempt, PinResult.cancelled);
    await logout;
    expect(lock.isOpen, isFalse);
    expect(store, isEmpty);
  });
}
