import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/android_auth_api.dart';
import 'package:ideal_invention/features/accounts/android_session.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/pin_lock.dart';

const _vault = AndroidVault();
final _pair = AndroidTokens('r' * 43, 's' * 43);
final _pin = '6' * 6;

Future<void> _requireFixture() async {
  final pair = await _vault.read();
  if (pair?.access != _pair.access || pair?.refresh != _pair.refresh) {
    throw StateError('Missing restart fixture or unexpected credentials');
  }
  final record = await _vault.readPinRecord();
  try {
    if (record != null && record.length <= 200) {
      if (jsonDecode(record) case {'remaining': 4}) return;
    }
  } on FormatException {
    // A decoder exception includes its input. Never print the stored record.
    throw StateError('Invalid restart fixture');
  }
  throw StateError('The first failed attempt did not persist');
}

// Retain only synthetic test data across the deliberate process stop.
Future<void> prepareRestart() async {
  if (await _vault.hasSession() || await _vault.readPinRecord() != null) {
    throw StateError('A clean test installation is required');
  }
  final lock = PinLock();
  expect(await lock.enroll(_pin), PinResult.open);
  await _vault.save(_pair);
  lock.lock();
  expect(await lock.unlock('7' * 6), PinResult.invalid);
  expect(lock.isOpen, isFalse);
  await _requireFixture();
}

Future<void> verifyRestart() async {
  await _requireFixture();
  final session = AndroidSession(
    AndroidAuthApi(
      Uri.https('shop.example.test'),
      MockClient((_) async => fail('Offline PIN check attempted a request')),
    ),
  );
  addTearDown(session.dispose);
  expect(session.isOpen, isFalse);
  expect(await session.lockAndCheck(), isTrue);
  expect(session.isOpen, isFalse);
  expect(await session.unlock(_pin), PinResult.open);
  expect(session.isOpen, isTrue);
  session.lock();
  await PinLock().endSession();
  expect(await _vault.hasSession(), isFalse);
  expect(await _vault.readPinRecord() == null, isTrue);
}
