import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:hashlib/hashlib.dart';
import 'package:hashlib/random.dart';

import 'android_vault.dart';

enum PinResult { open, invalid, exhausted, unavailable, busy, cancelled }

// One foreground isolate owns the vault. Never send the vault or the lock
// state to the worker that performs the slow password check.
String _createVerifier(String pin) => argon2id(
  utf8.encode(pin),
  randomBytes(16),
  security: Argon2Security.owasp2,
  hashLength: 32,
).encoded();

bool _verify((String, String) input) => argon2Verify(
  input.$1,
  utf8.encode(input.$2),
  maxMemoryKB: 19456,
  maxIterations: 2,
  maxParallelism: 1,
);

abstract interface class LocalLock {
  bool get isOpen;
  void lock();
  Future<PinResult> enroll(String pin);
  Future<PinResult> unlock(String pin);
}

final class PinLock implements LocalLock {
  static const _vault = AndroidVault();
  static const _limit = 5;
  static Completer<void>? _pending;
  static final _format = RegExp(
    r'^\$argon2id\$v=19\$m=19456,t=2,p=1\$[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}$',
  );
  static int _generation = 0;
  int? _openedAt;
  bool get isOpen => _openedAt == _generation;

  void lock() {
    _generation++;
  }

  // Invalidate in-flight checks and wait for outstanding vault writes before
  // removing credentials. A failed delete must be surfaced to the caller.
  Future<void> endSession() async {
    lock();
    final previous = _pending;
    final done = _pending = Completer<void>();
    try {
      if (previous != null) await previous.future;
      await _vault.clear();
      await _vault.clearPinRecord();
    } finally {
      _finish(done);
    }
  }

  void _finish(Completer<void> done) {
    if (_pending == done) _pending = null;
    done.complete();
  }

  // Enrollment may only happen before committing a new authenticated session.
  Future<PinResult> enroll(String pin) => _attempt(pin, enroll: true);
  Future<PinResult> unlock(String pin) => _attempt(pin, enroll: false);

  Future<PinResult> _attempt(String pin, {required bool enroll}) async {
    if (_pending != null) return PinResult.busy;
    lock();
    if (pin.length != 6 || RegExp('[^0-9]').hasMatch(pin)) {
      return PinResult.invalid;
    }
    final done = _pending = Completer<void>();
    final generation = _generation;
    try {
      final saved = await _vault.readPinRecord();
      if (enroll) {
        if (saved != null || await _vault.read() != null) {
          return PinResult.unavailable;
        }
        final verifier = await compute(_createVerifier, pin);
        if (generation != _generation) return PinResult.cancelled;
        await _persist(verifier, _limit);
      } else {
        if (saved == null || saved.length > 200) return PinResult.unavailable;
        final data = jsonDecode(saved);
        if (data case {'verifier': String verifier, 'remaining': int left}
            when data.length == 2 &&
                _format.hasMatch(verifier) &&
                left >= 0 &&
                left <= _limit) {
          if (left == 0) return PinResult.exhausted;
          if (generation != _generation) return PinResult.cancelled;
          // Reserve the attempt before verifying so interruption cannot grant
          // unlimited retries. A failed write never authorizes the caller.
          await _persist(verifier, left - 1);
          final matches = await compute(_verify, (verifier, pin));
          if (generation != _generation) return PinResult.cancelled;
          if (!matches) {
            return left == 1 ? PinResult.exhausted : PinResult.invalid;
          }
          await _persist(verifier, _limit);
        } else {
          return PinResult.unavailable;
        }
      }
      if (generation != _generation) return PinResult.cancelled;
      _openedAt = generation;
      return PinResult.open;
    } on Exception {
      return PinResult.unavailable;
    } finally {
      _finish(done);
    }
  }

  Future<void> _persist(String verifier, int remaining) => _vault.savePinRecord(
    jsonEncode({'verifier': verifier, 'remaining': remaining}),
  );
}
