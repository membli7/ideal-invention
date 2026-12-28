import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/barcode_camera.dart';
import 'package:ideal_invention/features/catalog/scan_panel.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

class FakeCamera implements BarcodeCamera {
  bool stopped = false;
  bool denied = false;
  Completer<void>? starting;
  late ValueChanged<String> frame;
  @override
  Future<void> start(ValueChanged<String> onRead) async {
    frame = onRead;
    await starting?.future;
    if (denied) throw StateError('permission');
  }

  @override
  Future<void> stop() async {
    stopped = true;
  }

  @override
  Widget preview() => const SizedBox();
}

void main() {
  late FakeCamera camera;
  String? used;
  bool cancelled = false;
  setUp(() {
    camera = FakeCamera();
    used = null;
    cancelled = false;
  });
  Future<void> start(WidgetTester t, {bool sw = false}) async {
    t.view.physicalSize = const Size(320, 456);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(
      MaterialApp(
        locale: Locale(sw ? 'sw' : 'en'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        home: ScanPanel(
          camera: camera,
          onCancel: () => cancelled = true,
          onUse: (value) => used = value,
        ),
      ),
    );
    await t.pump();
  }

  for (final sw in [false, true]) {
    testWidgets('stop before review and explicitly accept digits sw=$sw', (
      t,
    ) async {
      await start(t, sw: sw);
      camera.frame('4006381333931');
      await t.pumpAndSettle();
      expect(camera.stopped, isTrue);
      expect(used, isNull);
      expect(find.text('4006381333931'), findsOneWidget);
      camera.frame('96385074');
      await t.tap(find.text(sw ? 'Tumia msimbo' : 'Use barcode'));
      await t.pumpAndSettle();
      expect(used, '4006381333931');
    });
    testWidgets('permission error preserves manual entry sw=$sw', (t) async {
      camera.denied = true;
      await start(t, sw: sw);
      await t.pumpAndSettle();
      expect(camera.stopped, isTrue);
      await t.tap(find.text(sw ? 'Andika mwenyewe' : 'Enter manually'));
      await t.pumpAndSettle();
      expect(cancelled, isTrue);
      expect(used, isNull);
    });
  }
  testWidgets('background stops camera before late permission result', (
    t,
  ) async {
    camera.starting = Completer<void>();
    await start(t);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await t.pump();
    expect(camera.stopped, isTrue);
    camera.starting!.complete();
    camera.frame('4006381333931');
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
    expect(used, isNull);
    expect(find.text('4006381333931'), findsNothing);
  });
  testWidgets('dispose suppresses late frames', (t) async {
    await start(t);
    await t.pumpWidget(const SizedBox());
    camera.frame('4006381333931');
    await t.pumpAndSettle();
    expect(camera.stopped, isTrue);
    expect(t.takeException(), isNull);
    expect(used, isNull);
  });
}
