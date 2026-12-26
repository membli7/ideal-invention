import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import '../test/support/restart.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  const stage = String.fromEnvironment('RESTART_STAGE', defaultValue: 'both');
  testWidgets('PIN and secure storage restart check ($stage)', (_) async {
    switch (stage) {
      case 'prepare':
        await prepareRestart();
      case 'verify':
        await verifyRestart();
      case 'both':
        // Default suite checks the fixture in one process only.
        await prepareRestart();
        await verifyRestart();
      default:
        fail('Unknown restart stage');
    }
  });
}
