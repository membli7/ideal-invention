import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/login_challenge.dart';
import 'package:ideal_invention/features/catalog/product_browser.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';
import 'package:ideal_invention/features/catalog/product_write.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

import 'support/products.dart';

void main() {
  final writes = <ProductWrite>[];
  late Future<void> Function() result;
  int reads = 0;
  bool denied = false;
  Future<void> start(
    WidgetTester t, {
    bool sw = false,
    bool owner = true,
    bool empty = false,
  }) async {
    writes.clear();
    reads = 0;
    denied = false;
    result = () async {};
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(
      MaterialApp(
        locale: Locale(sw ? 'sw' : 'en'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        home: StatefulBuilder(
          builder: (context, update) => denied
              ? const SizedBox()
              : ProductBrowser(
                  shopId: '32345678-1234-4234-8234-123456789abc',
                  name: 'Demo',
                  load: (q) async {
                    reads++;
                    return ProductPage.decode(
                      productList(
                        owner: owner,
                        empty: empty && reads == 1,
                      ).bodyBytes,
                      null,
                      managementHint: owner ? '1' : null,
                    );
                  },
                  write: (change) async {
                    writes.add(change);
                    await result();
                  },
                  onBack: () => fail('unexpected back'),
                  onDenied: (_) => update(() => denied = true),
                ),
        ),
      ),
    );
    await t.pumpAndSettle();
  }

  Future<void> tap(WidgetTester t, String text) async {
    final button = find.text(text);
    await t.ensureVisible(button);
    await t.pumpAndSettle();
    await t.tap(button);
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  }

  final fields = find.byType(TextField);
  for (final sw in [false, true]) {
    testWidgets(
      'new product validates precision, reloads after success sw=$sw',
      (t) async {
        await start(t, sw: sw, empty: true);
        await tap(t, sw ? 'Ongeza bidhaa' : 'Add product');
        expect(fields, findsNWidgets(6));
        final labels = ['Milk', 'Maziwa', 'L', '00123', '45.905', '2.345'];
        for (final (i, value) in labels.indexed) {
          await t.enterText(fields.at(i), value);
        }
        final save = sw ? 'Hifadhi' : 'Save';
        await tap(t, save);
        expect(writes, isEmpty);
        expect(find.textContaining(sw ? 'Kagua' : 'Check'), findsOneWidget);
        await t.enterText(fields.at(4), '45.90');
        await tap(t, save);
        expect(writes.single.data['barcode'], '00123');
        expect(writes.single.data['sell_price_cents'], '4590');
        expect(writes.single.data['reorder_thousandths'], '2345');
        expect(reads, 2);
        expect(find.text(sw ? 'Maziwa' : 'Milk'), findsOneWidget);
      },
    );
    testWidgets(
      'archive requires confirmation and sends only version and key sw=$sw',
      (t) async {
        await start(t, sw: sw);
        final archive = sw ? 'Ondoa kwenye orodha' : 'Archive';
        await tap(t, archive);
        expect(writes, isEmpty);
        expect(find.text(sw ? 'Maziwa' : 'Milk'), findsOneWidget);
        await tap(t, sw ? 'Ghairi' : 'Cancel');
        expect(writes, isEmpty);
        await tap(t, archive);
        await tap(t, sw ? 'Thibitisha' : 'Confirm');
        expect(writes.single.path, endsWith('/archive'));
        expect(
          writes.single.data.keys,
          unorderedEquals(['request_id', 'version']),
        );
        expect(reads, 2);
      },
    );
  }
  testWidgets(
    'edit freezes unconfirmed write, retries same key, handles conflict',
    (t) async {
      await start(t);
      await tap(t, 'Edit');
      expect(find.text('45.90'), findsOneWidget);
      expect(find.text('1.000'), findsOneWidget);
      await t.enterText(fields.at(4), '49.99');
      result = () async => throw const AuthFailure();
      await tap(t, 'Save');
      expect(writes.single.path, endsWith('/edit'));
      expect(writes.single.data['sell_price_cents'], '4999');
      expect(writes.single.data['version'], '1');
      expect(t.widget<TextField>(fields.first).enabled, isFalse);
      result = () async => throw const AuthFailure(409);
      await tap(t, 'Try again');
      expect(writes.last, same(writes.first));
      expect(find.textContaining('conflict'), findsOneWidget);
      expect(find.text('Try again'), findsNothing);
      await tap(t, 'Reload catalog');
      expect(reads, 2);
    },
  );
  testWidgets(
    'in-flight write is single submit, denied completion invalidates view',
    (t) async {
      await start(t);
      await tap(t, 'Edit');
      final pending = Completer<void>();
      result = () => pending.future;
      await t.ensureVisible(find.text('Save'));
      await t.pumpAndSettle();
      await t.tap(find.text('Save'));
      await t.tap(find.text('Save'));
      await t.pump();
      expect(writes, hasLength(1));
      pending.completeError(const AuthFailure(403));
      await t.pumpAndSettle();
      expect(denied, isTrue);
      expect(fields, findsNothing);
    },
  );
  testWidgets('no writes available to attendants or on archived rows', (
    t,
  ) async {
    void absent() {
      for (final name in ['Add product', 'Edit', 'Archive']) {
        expect(find.text(name), findsNothing);
      }
    }

    await start(t, owner: false);
    absent();
    await t.pumpWidget(const SizedBox());
    await start(t);
    await tap(t, 'Archived');
    absent();
  });
}
