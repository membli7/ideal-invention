import 'dart:async';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/login_challenge.dart';
import 'package:ideal_invention/features/catalog/photo_panel.dart';
import 'package:ideal_invention/features/catalog/photo_picker.dart';
import 'package:ideal_invention/features/catalog/photo_workspace.dart';
import 'package:ideal_invention/features/catalog/photo_write.dart';
import 'package:ideal_invention/features/catalog/product_page.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

import 'support/jpeg.dart';
import 'support/products.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  final writes = <PhotoWrite>[];
  late PhotoWorkspace workspace;
  late Future<Uint8List?> Function() pick;
  late Future<void> Function() post;
  late Future<Uint8List> Function() read;
  bool closed = false, denied = false, reload = false;
  setUp(() {
    writes.clear();
    closed = denied = reload = false;
    pick = () async => markedJpeg();
    read = () async => throw const AuthFailure(404);
    post = () async {};
    workspace = PhotoWorkspace(
      read: (_) => read(),
      write: (w) {
        writes.add(w);
        return post();
      },
      pick: () => pick(),
    );
  });
  Future<void> start(
    WidgetTester t, {
    bool sw = false,
    bool owner = true,
  }) async {
    t.view.physicalSize = const Size(320, 480);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final page = ProductPage.decode(
      productList(owner: owner).bodyBytes,
      null,
      managementHint: owner ? '1' : null,
    );
    await t.pumpWidget(
      MaterialApp(
        locale: Locale(sw ? 'sw' : 'en'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        home: PhotoPanel(
          shop: shop,
          name: 'Demo',
          product: page.products.single,
          workspace: workspace,
          canManage: owner,
          onClose: (refresh) {
            closed = true;
            reload = refresh;
          },
          onDenied: (_) => denied = true,
        ),
      ),
    );
    await t.pumpAndSettle();
  }

  Future<void> tap(WidgetTester t, String text) async {
    await t.ensureVisible(find.text(text));
    await t.pumpAndSettle();
    await t.tap(find.text(text));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  }

  for (final sw in [false, true]) {
    testWidgets('owner previews locally before explicit save sw=$sw', (
      t,
    ) async {
      await start(t, sw: sw);
      expect(find.text(sw ? 'Maziwa' : 'Milk'), findsOneWidget);
      await tap(t, sw ? 'Chagua picha' : 'Choose photo');
      expect(writes, isEmpty);
      expect(find.byType(Image), findsOneWidget);
      await tap(t, sw ? 'Hifadhi picha' : 'Save photo');
      expect(writes.single.version, 1);
      expect(closed && reload, isTrue);
      expect(workspace.pending, isFalse);
    });
    testWidgets('attendant sees current photo without upload controls sw=$sw', (
      t,
    ) async {
      read = () async => markedJpeg();
      await start(t, owner: false, sw: sw);
      expect(find.byType(Image), findsOneWidget);
      expect(find.text(sw ? 'Chagua picha' : 'Choose photo'), findsNothing);
      await tap(t, sw ? 'Ghairi' : 'Cancel');
      expect(closed && !reload, isTrue);
      expect(writes, isEmpty);
    });
  }
  testWidgets('uncertain save retains request and conflict forces refresh', (
    t,
  ) async {
    await start(t);
    await tap(t, 'Choose photo');
    post = () async => throw const AuthFailure();
    await tap(t, 'Save photo');
    expect(find.text('Choose photo'), findsNothing);
    post = () async => throw const AuthFailure(409);
    await tap(t, 'Try again');
    expect(writes.last, same(writes.first));
    expect(find.text('Try again'), findsNothing);
    await tap(t, 'Reload catalog');
    expect(reload, isTrue);
  });
  testWidgets('failed selection and denied upload', (t) async {
    await start(t);
    pick = () async => throw const PhotoPickFailure();
    await tap(t, 'Choose photo');
    expect(find.text('Save photo'), findsNothing);
    pick = () async => markedJpeg();
    await tap(t, 'Choose photo');
    post = () async => throw const AuthFailure(403);
    await tap(t, 'Save photo');
    expect(denied, isTrue);
    expect(workspace.pending, isFalse);
  });
  testWidgets('logout drops late picker result', (t) async {
    final wait = Completer<Uint8List?>();
    pick = () => wait.future;
    await start(t);
    await t.tap(find.text('Choose photo'));
    await t.pump();
    expect(workspace.pending, isTrue);
    expect(workspace.forShop('another'), isNull);
    await t.pumpWidget(const SizedBox());
    workspace.clear();
    wait.complete(markedJpeg());
    await t.pumpAndSettle();
    expect(workspace.pending, isFalse);
    expect(writes, isEmpty);
  });
  testWidgets('invalid replacement cannot leave previous upload enabled', (
    t,
  ) async {
    await start(t);
    await tap(t, 'Choose photo');
    expect(find.text('Save photo'), findsOneWidget);
    pick = () async => throw const PhotoPickFailure(oversized: true);
    await tap(t, 'Choose photo');
    expect(find.text('Save photo'), findsNothing);
    expect(workspace.selection, isNull);
  });
}
