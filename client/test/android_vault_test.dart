import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';

import 'support/vault_probe.dart';

void main() {
  final messenger =
      TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger;
  const channel = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  const vault = AndroidVault();
  final data = <String, String>{};
  final calls = <String>[];
  var broken = false;
  setUp(() {
    data.clear();
    calls.clear();
    broken = false;
    messenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call.method);
      final args = call.arguments as Map;
      final options = args['options'] as Map;
      expect(options['resetOnError'], 'false');
      expect(options['storageNamespace'], 'shop_session_v1');
      final key = args['key'] as String;
      if (broken)
        throw PlatformException(code: 'unavailable', message: 'private detail');
      switch (call.method) {
        case 'write':
          data[key] = args['value'] as String;
          return null;
        case 'read':
          return data[key];
        case 'delete':
          data.remove(key);
          return null;
        default:
          fail('Unexpected storage operation');
      }
    });
  });
  tearDown(() {
    messenger.setMockMethodCallHandler(channel, null);
    debugDefaultTargetPlatformOverride = null;
  });

  test(
    'stores the pair in one write, replaces both and clears only the session',
    () async {
      expect(await vault.read(), isNull);
      data['other'] = 'keep';
      final first = AndroidTokens('a' * 43, 'b' * 43);
      await vault.save(first);
      expect(calls, ['read', 'write']);
      expect(first.toString(), isNot(contains(first.access)));
      final restored = await const AndroidVault().read();
      expect(restored!.access, first.access);
      expect(restored.refresh, first.refresh);
      await vault.save(AndroidTokens('c' * 43, 'd' * 43));
      expect((await vault.read())!.access, 'c' * 43);
      expect((await vault.read())!.refresh, 'd' * 43);
      expect(data.length, 2);
      await vault.clear();
      await vault.clear();
      expect(await vault.read(), isNull);
      expect(data, {'other': 'keep'});
    },
  );

  test('rejects malformed and mixed pairs before writing', () {
    for (final invalid in ['', 'a' * 42, 'b' * 44, 'c' * 42 + '!', 'd' * 43]) {
      expect(() => AndroidTokens(invalid, 'd' * 43), throwsFormatException);
      expect(() => AndroidTokens('d' * 43, invalid), throwsFormatException);
    }
    expect(calls, isEmpty);
  });

  test('corrupt storage fails closed without disclosing raw data', () async {
    await vault.save(AndroidTokens('a' * 43, 'b' * 43));
    for (final value in [
      'private detail',
      '[]',
      '{}',
      jsonEncode({'access': 'a' * 43, 'refresh': 4}),
      jsonEncode({'access': 'a' * 43, 'refresh': 'b' * 43, 'extra': true}),
    ]) {
      data[data.keys.single] = value;
      await expectLater(
        vault.read(),
        throwsA(
          isA<VaultFailure>().having(
            (e) => e.toString(),
            'description',
            isNot(contains('private detail')),
          ),
        ),
      );
    }
  });

  test(
    'reports plugin failures without fallback or leaking diagnostics',
    () async {
      broken = true;
      for (final action in [
        vault.read,
        vault.clear,
        () => vault.save(AndroidTokens('a' * 43, 'b' * 43)),
      ]) {
        await expectLater(
          action(),
          throwsA(
            isA<VaultFailure>().having(
              (e) => e.toString(),
              'description',
              isNot(contains('private detail')),
            ),
          ),
        );
      }
      expect(data, isEmpty);
    },
  );

  test('storage diagnostics never expose untrusted platform data', () async {
    for (final error in [
      PlatformException(
        code: 'private',
        message: 'private',
        details: 'private',
      ),
      MissingPluginException('private'),
      const FormatException('private'),
    ]) {
      expect(vaultDiagnostic(error), isNot(contains('private')));
    }
    expect(vaultDiagnostic(MissingPluginException()), contains('registration'));
    expect(
      vaultDiagnostic(
        PlatformException(
          code: 'private',
          details: 'java.lang.SecurityException: private at FlutterSecureStorage.java:22',
        ),
      ),
      'SecurityException FlutterSecureStorage.java:22',
    );
    broken = true;
    await expectLater(
      probeVault(),
      throwsA(
        isA<StateError>().having(
          (e) => e.message,
          'safe category',
          'platform failure',
        ),
      ),
    );
    expect(calls, ['read']);
    expect(data, isEmpty);
  });

  test('other platforms cannot access Android storage', () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.linux;
    await expectLater(vault.read(), throwsA(isA<VaultFailure>()));
    await expectLater(vault.clear(), throwsA(isA<VaultFailure>()));
    await expectLater(
      vault.save(AndroidTokens('a' * 43, 'b' * 43)),
      throwsA(isA<VaultFailure>()),
    );
    expect(calls, isEmpty);
    debugDefaultTargetPlatformOverride = null;
  });
}
