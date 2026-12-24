import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

final class AndroidTokens {
  AndroidTokens(this.access, this.refresh) {
    if (!_valid(access) || !_valid(refresh) || access == refresh) {
      throw const FormatException();
    }
  }

  final String access;
  final String refresh;

  static bool _valid(String token) =>
      token.length == 43 && !RegExp('[^A-Za-z0-9_-]').hasMatch(token);
}

// Keep platform diagnostics and malformed credential content out of errors.
final class VaultFailure implements Exception {
  const VaultFailure();
}

final class AndroidVault {
  const AndroidVault();

  static const _storage = FlutterSecureStorage(
    aOptions: AndroidOptions(
      storageNamespace: 'shop_session_v1',
      resetOnError: false,
    ),
  );
  static const _key = 'tokens';
  static const _pin = 'local_pin_v1';

  Future<bool> hasSession() => _guard(
    () => _storage.containsKey(key: _key).timeout(const Duration(seconds: 10)),
  );

  Future<void> clearPinRecord() => _guard(() => _storage.delete(key: _pin));

  Future<String?> readPinRecord() => _guard(() => _storage.read(key: _pin));

  Future<void> savePinRecord(String record) =>
      _guard(() => _storage.write(key: _pin, value: record));

  Future<T> _guard<T>(Future<T> Function() operation) async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
      throw const VaultFailure();
    }
    try {
      return await operation();
    } on Exception {
      throw const VaultFailure();
    }
  }

  Future<void> save(AndroidTokens pair) => _guard(
    () => _storage.write(
      key: _key,
      value: jsonEncode({'access': pair.access, 'refresh': pair.refresh}),
    ),
  );

  Future<AndroidTokens?> read() => _guard(() async {
    final raw = await _storage.read(key: _key);
    if (raw == null) return null;
    if (raw.length > 128) throw const VaultFailure();
    final decoded = jsonDecode(raw);
    if (decoded case {'access': String access, 'refresh': String refresh}
        when decoded.length == 2) {
      return AndroidTokens(access, refresh);
    }
    throw const VaultFailure();
  });

  Future<void> clear() => _guard(() => _storage.delete(key: _key));
}
