import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/main.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  const channel = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  for (final stored in [true, false, null]) {
    testWidgets(
      'session presence $stored gates Android startup without reading tokens',
      (tester) async {
        final calls = <String>[];
        tester.binding.handleAppLifecycleStateChanged(
          AppLifecycleState.resumed,
        );
        tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          channel,
          (call) async {
            calls.add(call.method);
            expect(call.arguments['key'], 'tokens');
            if (stored == null) throw PlatformException(code: 'unavailable');
            return stored;
          },
        );
        await tester.pumpWidget(const ShopApp(locale: Locale('en')));
        await tester.pumpAndSettle();
        expect(calls, ['containsKey']);
        expect(
          find.byType(TextField),
          stored == true ? findsOneWidget : findsNothing,
        );
        expect(find.byType(ShopHome), findsNothing);
        if (stored == null)
          expect(find.text('Unable to unlock. Sign in again.'), findsOneWidget);
        if (stored == false) expect(find.text('Shop records'), findsOneWidget);
        tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          channel,
          null,
        );
      },
    );
  }

  testWidgets('a stalled secure storage check fails closed', (tester) async {
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      (call) => Completer<bool>().future,
    );
    await tester.pumpWidget(const ShopApp(locale: Locale('en')));
    await tester.pump(const Duration(seconds: 11));
    await tester.pump();
    expect(find.text('Unable to unlock. Sign in again.'), findsOneWidget);
    expect(find.byType(ShopHome), findsNothing);
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
}
