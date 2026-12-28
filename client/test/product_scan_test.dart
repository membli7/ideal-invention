import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/barcode_camera.dart';
import 'package:ideal_invention/features/catalog/product_browser.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';
import 'package:ideal_invention/features/catalog/product_query.dart';
import 'package:ideal_invention/features/catalog/product_write.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

import 'support/products.dart';

class _Sensor implements BarcodeCamera {
  late ValueChanged<String> emit;
  @override
  Future<void> start(ValueChanged<String> onRead) async {
    emit = onRead;
  }

  @override
  Future<void> stop() async {}
  @override
  Widget preview() => const SizedBox();
}

void main() {
  final reads = <ProductQuery>[];
  final writes = <ProductWrite>[];
  late _Sensor sensor;
  Future<void> start(
    WidgetTester t, {
    bool owner = false,
    bool sw = false,
  }) async {
    reads.clear();
    writes.clear();
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(
      MaterialApp(
        locale: Locale(sw ? 'sw' : 'en'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        home: ProductBrowser(
          shopId: '32345678-1234-4234-8234-123456789abc',
          name: 'Demo',
          createCamera: () => sensor = _Sensor(),
          load: (query) async {
            reads.add(query);
            return ProductPage.decode(
              productList(owner: owner).bodyBytes,
              null,
              managementHint: owner ? '1' : null,
            );
          },
          write: (change) async => writes.add(change),
          onBack: () => fail('back'),
          onDenied: (_) => fail('denied'),
        ),
      ),
    );
    await t.pumpAndSettle();
  }

  Future<void> tap(WidgetTester t, Finder f) async {
    await t.ensureVisible(f);
    await t.pumpAndSettle();
    await t.tap(f);
    await t.pumpAndSettle();
  }

  final scan = find.byTooltip('Scan barcode');
  final fields = find.byType(TextField);
  testWidgets('attendant chooses exact lookup after scan review', (t) async {
    await start(t);
    await t.enterText(fields, 'tea');
    await tap(t, scan);
    sensor.emit('4006381333931');
    await t.pumpAndSettle();
    await tap(t, find.text('Use barcode'));
    expect(reads, hasLength(1));
    expect(find.text('4006381333931'), findsOneWidget);
    await tap(t, find.byTooltip('Search'));
    expect(reads.last.barcode, '4006381333931');
    expect(reads.last.term, isNull);
    expect(writes, isEmpty);
    expect(find.text('Add product'), findsNothing);
  });
  testWidgets('cancel keeps current search and mode', (t) async {
    await start(t);
    await t.enterText(fields, 'tea');
    await tap(t, scan);
    await tap(t, find.text('Enter manually'));
    await tap(t, find.byTooltip('Search'));
    expect(reads.last.term, 'tea');
    expect(reads.last.barcode, isNull);
  });
  testWidgets('Swahili new product keeps typed fields and waits for Save', (
    t,
  ) async {
    await start(t, owner: true, sw: true);
    await tap(t, find.text('Ongeza bidhaa'));
    for (final (i, value) in ['Milk', 'Maziwa', 'L', 'old', '45.90'].indexed) {
      await t.enterText(fields.at(i), value);
    }
    final button = find.byTooltip('Changanua msimbo');
    await tap(t, button);
    await tap(t, find.text('Andika mwenyewe'));
    expect(find.text('old'), findsOneWidget);
    await tap(t, button);
    sensor.emit('96385074');
    await t.pumpAndSettle();
    await tap(t, find.text('Tumia msimbo'));
    expect(writes, isEmpty);
    expect(find.text('Milk'), findsOneWidget);
    await tap(t, find.text('Hifadhi'));
    expect(writes.single.data['barcode'], '96385074');
    expect(writes.single.data['sell_price_cents'], '4590');
  });
  testWidgets('edit supports scans, archive cannot open a camera', (t) async {
    await start(t, owner: true);
    await tap(t, find.text('Archive'));
    expect(scan, findsNothing);
    await tap(t, find.text('Cancel'));
    await tap(t, find.text('Edit'));
    await tap(t, scan);
    sensor.emit('96385074');
    await t.pumpAndSettle();
    await tap(t, find.text('Use barcode'));
    await tap(t, find.text('Save'));
    expect(writes.single.data['barcode'], '96385074');
  });
}
