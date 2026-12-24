import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/main.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  for (final entry in {'en': 'Shop records', 'sw': 'Rekodi za duka'}.entries) {
    testWidgets('Displays the ${entry.key} title on a narrow screen', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 568);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(ShopApp(locale: Locale(entry.key)));
      await tester.pumpAndSettle();
      expect(find.text(entry.value), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
