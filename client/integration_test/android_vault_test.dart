import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:ideal_invention/features/accounts/pin_lock.dart';
import 'package:integration_test/integration_test.dart';

import '../test/support/session_round_trip.dart';
import '../test/support/vault_probe.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'Android sign-in, relock, rotation and cleanup',
    (_) => sessionRoundTrip(),
  );
  testWidgets('Android secure storage round trip on an empty test install', (
    tester,
  ) async {
    const vault = AndroidVault();
    expect(await vault.readPinRecord() == null, isTrue);
    expect(await vault.read(), isNull);
    addTearDown(vault.clear);
    final pair = AndroidTokens('a' * 43, 'b' * 43);
    await vault.save(pair);
    final stored = await vault.read();
    expect(stored?.access == pair.access, isTrue);
    expect(stored?.refresh == pair.refresh, isTrue);
    await vault.clear();
    expect(await vault.read(), isNull);
  });

  testWidgets('PIN rejects a wrong guess and unlocks a new lock instance', (
    tester,
  ) async {
    const vault = AndroidVault();
    expect(await vault.readPinRecord() == null, isTrue);
    expect(await vault.read(), isNull);
    final lock = PinLock();
    addTearDown(lock.endSession);
    final pin = '1' * 6;
    expect(await lock.enroll(pin), PinResult.open);
    lock.lock();
    expect(lock.isOpen, isFalse);
    final restored = PinLock();
    expect(await restored.unlock('2' * 6), PinResult.invalid);
    expect(await restored.unlock(pin), PinResult.open);
  });
  testWidgets("secure storage plugin read", (_) => probeVault());
}
