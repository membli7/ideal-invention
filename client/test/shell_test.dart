import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/main.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('language switch works both ways on a narrow screen', (t) async {
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(const ShopApp(locale: Locale('sw')));
    await t.pumpAndSettle();
    for (final entry in {
      'English': 'Shop records',
      'Kiswahili': 'Rekodi za duka',
    }.entries) {
      final target = find.text(entry.key);
      expect(target, findsOneWidget);
      final size = t.getSize(
        find.ancestor(of: target, matching: find.bySubtype<TextButton>()),
      );
      expect(size.width, greaterThanOrEqualTo(48));
      expect(size.height, greaterThanOrEqualTo(48));
      await t.tap(target);
      await t.pumpAndSettle();
      expect(find.text(entry.value), findsOneWidget);
      expect(t.takeException(), isNull);
    }
  });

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
