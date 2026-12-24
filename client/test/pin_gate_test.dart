import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/pin_gate.dart';
import 'package:ideal_invention/features/accounts/pin_lock.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

class FakeLock implements LocalLock {
  @override
  bool isOpen = false;
  int submissions = 0;
  Completer<PinResult>? pending;
  @override
  void lock() => isOpen = false;
  @override
  Future<PinResult> unlock(String pin) async {
    submissions++;
    if (pending != null) return pending!.future;
    isOpen = pin == '3' * 6;
    return isOpen ? PinResult.open : PinResult.invalid;
  }

  @override
  Future<PinResult> enroll(String pin) => unlock(pin);
}

void main() {
  for (final locale in ['en', 'sw']) {
    final sw = locale == 'sw';
    late FakeLock lock;
    Future<void> start(WidgetTester tester, {bool enroll = false}) async {
      lock = FakeLock();
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      tester.view.physicalSize = const Size(320, 568);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          locale: Locale(locale),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          home: PinGate(
            lock: lock,
            enroll: enroll,
            child: const Text('private'),
          ),
        ),
      );
      await tester.pumpAndSettle();
    }

    Future<void> enter(WidgetTester tester, String digit) async {
      final input = find.byType(TextField);
      expect(tester.widget<TextField>(input).obscureText, isTrue);
      await tester.enterText(input, digit * 6);
      await tester.pump();
      await tester.tap(find.byType(FilledButton));
      await tester.pump();
    }

    testWidgets('unlock, failed guess and background lock in $locale', (
      tester,
    ) async {
      await start(tester);
      expect(find.text('private'), findsNothing);
      expect(find.text(sw ? 'Fungua' : 'Unlock'), findsOneWidget);
      await enter(tester, '2');
      expect(
        find.text(sw ? 'PIN si sahihi.' : 'Incorrect PIN.'),
        findsOneWidget,
      );
      expect(
        tester.widget<TextField>(find.byType(TextField)).controller!.text,
        isEmpty,
      );
      await enter(tester, '3');
      expect(find.text('private'), findsOneWidget);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await tester.pump();
      expect(lock.isOpen, isFalse);
      expect(find.text('private'), findsNothing);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.byType(TextField), findsOneWidget);
    });
    testWidgets('confirmation must match before enrollment in $locale', (
      tester,
    ) async {
      await start(tester, enroll: true);
      await enter(tester, '3');
      await enter(tester, '4');
      expect(lock.submissions, 0);
      expect(
        find.text(sw ? 'PIN hazilingani.' : 'PINs do not match.'),
        findsOneWidget,
      );
      await enter(tester, '3');
      await enter(tester, '3');
      expect(lock.submissions, 1);
      expect(find.text('private'), findsOneWidget);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.text(sw ? 'Fungua' : 'Unlock'), findsOneWidget);
    });
    testWidgets('late results cannot unlock after backgrounding in $locale', (
      tester,
    ) async {
      await start(tester);
      lock.pending = Completer<PinResult>();
      await enter(tester, '3');
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      lock.pending!.complete(PinResult.open);
      await tester.pumpAndSettle();
      expect(find.text('private'), findsNothing);
    });
  }
}
