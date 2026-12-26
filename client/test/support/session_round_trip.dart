import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_session.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/pin_lock.dart';

/// Fake the network only. The host test supplies a storage channel, while
/// integration_test must use the actual plugin on an empty Android install.
Future<void> sessionRoundTrip() async {
  const vault = AndroidVault();
  if (await vault.hasSession() || await vault.readPinRecord() != null) {
    throw StateError('A clean test installation is required');
  }
  addTearDown(PinLock().endSession);

  final pin = '3' * 6;
  final code = '1' * 6;
  final issued = AndroidTokens('a' * 43, 'b' * 43);
  final rotated = AndroidTokens('c' * 43, 'd' * 43);
  var revoked = false;
  final posts = <String>[];

  http.Response pair(AndroidTokens tokens) => http.Response(
    jsonEncode({'access': tokens.access, 'refresh': tokens.refresh}),
    200,
    headers: {'content-type': 'application/json'},
  );

  Future<http.Response> respond(http.Request request) async {
    final path = request.url.path;
    if (path == '/auth/csrf' && request.method == 'GET') {
      return http.Response(
        '',
        204,
        headers: {'set-cookie': 'csrftoken=${'z' * 32}; Secure; Path=/'},
      );
    }
    expect(request.method, 'POST');
    posts.add(path);
    final bearer = request.headers['authorization'];
    switch (path) {
      case '/auth/otp/request':
        return http.Response('', 202);
      case '/auth/android/verify':
        expect(jsonDecode(request.body)['code'] == code, isTrue);
        return pair(issued);
      case '/auth/android/refresh':
        expect(bearer == 'Bearer ${issued.refresh}', isTrue);
        expect(await vault.hasSession(), isFalse);
        return revoked ? http.Response('', 401) : pair(rotated);
      case '/auth/android/logout':
        expect(bearer == 'Bearer ${rotated.access}', isTrue);
        return http.Response('', 204);
      default:
        fail('Unexpected auth request');
    }
  }

  AndroidSession fresh() {
    final api = AndroidAuthApi(
      Uri.https('shop.example.test'),
      MockClient(respond),
    );
    final session = AndroidSession(api);
    addTearDown(session.dispose);
    return session;
  }

  Future<void> checkEmpty() async {
    expect(await vault.hasSession(), isFalse);
    expect(await vault.readPinRecord() == null, isTrue);
  }

  Future<void> checkPair(AndroidTokens expected) async {
    final actual = await vault.read();
    expect(actual?.access == expected.access, isTrue);
    expect(actual?.refresh == expected.refresh, isTrue);
  }

  Future<AndroidSession> signIn() async {
    final session = fresh();
    final challenge = LoginChallenge('07' + '0' * 8);
    await session.request(challenge);
    await session.verify(challenge, code);
    expect(session.isOpen, isFalse);
    await checkEmpty();
    expect(await session.enroll(pin), PinResult.open);
    await checkPair(issued);
    return session;
  }

  (await signIn()).dispose();
  final restored = fresh();
  expect(await restored.lockAndCheck(), isTrue);
  expect(restored.isOpen, isFalse);
  expect(await restored.unlock('2' * 6), PinResult.invalid);
  expect(restored.isOpen, isFalse);
  expect(await restored.unlock(pin), PinResult.open);
  await restored.refresh();
  await checkPair(rotated);
  expect(await restored.logout(), isTrue);
  expect(restored.isOpen, isFalse);
  await checkEmpty();

  final other = await signIn();
  revoked = true;
  await expectLater(other.refresh(), throwsA(isA<AuthFailure>()));
  expect(other.isOpen, isFalse);
  await checkEmpty();
  expect(await fresh().unlock(pin), PinResult.unavailable);
  expect(posts, [
    '/auth/otp/request',
    '/auth/android/verify',
    '/auth/android/refresh',
    '/auth/android/logout',
    '/auth/otp/request',
    '/auth/android/verify',
    '/auth/android/refresh',
  ]);
}
