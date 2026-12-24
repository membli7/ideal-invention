import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/android_vault.dart';
import 'package:integration_test/integration_test.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('Android secure storage round trip on an empty test install', (
    tester,
  ) async {
    const vault = AndroidVault();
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
}
