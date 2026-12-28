import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/accounts/login_challenge.dart';
import 'package:ideal_invention/features/catalog/catalog_imports.dart';
import 'package:ideal_invention/features/catalog/csv_draft.dart';
import 'package:ideal_invention/features/catalog/csv_panel.dart';
import 'package:ideal_invention/features/catalog/csv_picker.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  const shop = '12345678-1234-4234-8234-123456789abc';
  const csv =
      'name_en,name_sw,unit,barcode,sell_price_kes,reorder_level\nMilk,Maziwa,L,001,45.90,0.125';
  const fields = {
    'name_en': 'Milk',
    'name_sw': 'Maziwa',
    'unit': 'L',
    'barcode': '001',
    'sell_price_cents': '4590',
    'reorder_thousandths': '125',
  };
  final posts = <CatalogUpload>[];
  late CsvDraft draft;
  late Future<List<int>?> Function() pick;
  late Future<List<int>> Function(CatalogUpload) reply;
  bool saved = false, back = false, denied = false;
  List<int> encode(Object value) => utf8.encode(jsonEncode(value));
  List<int> success(CatalogUpload u) =>
      encode({'ids': jsonDecode(utf8.decode(u.bytes))['request_ids']});
  setUp(() {
    posts.clear();
    saved = back = denied = false;
    pick = () async => utf8.encode(csv);
    reply = (u) async => u.confirm
        ? success(u)
        : encode({
            'rows': [
              {'line': 2, 'fields': fields},
            ],
          });
    draft = CsvDraft(
      shop,
      CatalogImports((upload) {
        posts.add(upload);
        return reply(upload);
      }),
      pick: () => pick(),
    );
  });
  Future<void> start(WidgetTester t, [bool sw = false]) async {
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(
      MaterialApp(
        locale: Locale(sw ? 'sw' : 'en'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        home: CsvPanel(
          name: 'Demo',
          draft: draft,
          onSaved: () => saved = true,
          onBack: () => back = true,
          onDenied: (_) => denied = true,
        ),
      ),
    );
    await t.pumpAndSettle();
  }

  Future<void> tap(WidgetTester t, String title) async {
    final button = find.text(title);
    await t.ensureVisible(button);
    await t.pumpAndSettle();
    await t.tap(button);
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  }

  for (final sw in [false, true]) {
    testWidgets('review before saving and exact values sw=$sw', (t) async {
      await start(t, sw);
      await tap(t, sw ? 'Chagua CSV' : 'Choose CSV');
      expect(posts, isEmpty);
      await tap(t, sw ? 'Hakiki' : 'Preview');
      expect(posts.single.confirm, isFalse);
      expect(find.textContaining('Milk'), findsOneWidget);
      expect(find.textContaining('Maziwa'), findsOneWidget);
      expect(find.textContaining('001'), findsOneWidget);
      expect(find.textContaining('45.90'), findsOneWidget);
      expect(find.textContaining('0.125'), findsOneWidget);
      await tap(t, sw ? 'Thibitisha' : 'Confirm');
      expect(posts.last.confirm, isTrue);
      expect(saved, isTrue);
    });
    testWidgets('error line blocks entire CSV sw=$sw', (t) async {
      reply = (_) async => encode({
        'rows': [
          {'line': 2, 'fields': fields},
          {'line': 3, 'error': 'barcode_taken'},
        ],
      });
      await start(t, sw);
      await tap(t, sw ? 'Chagua CSV' : 'Choose CSV');
      await tap(t, sw ? 'Hakiki' : 'Preview');
      expect(find.textContaining(sw ? 'Mstari 3' : 'Line 3'), findsOneWidget);
      expect(
        find.textContaining(sw ? 'unatumika' : 'already in use'),
        findsOneWidget,
      );
      expect(find.text(sw ? 'Thibitisha' : 'Confirm'), findsNothing);
      await tap(t, sw ? 'Ghairi' : 'Cancel');
      expect(back, isTrue);
      expect(posts, hasLength(1));
    });
  }
  testWidgets('cancel, invalid file and denied preview', (t) async {
    await start(t);
    pick = () async => null;
    await tap(t, 'Choose CSV');
    expect(find.text('Preview'), findsNothing);
    pick = () async => throw const CsvPickFailure(oversized: true);
    await tap(t, 'Choose CSV');
    expect(find.textContaining('128 KiB'), findsWidgets);
    pick = () async => utf8.encode(csv);
    await tap(t, 'Choose CSV');
    reply = (_) async => throw const AuthFailure(403);
    await tap(t, 'Preview');
    expect(denied, isTrue);
  });
  testWidgets(
    'ambiguous response freezes IDs until retry, conflict never resubmits',
    (t) async {
      await start(t);
      await tap(t, 'Choose CSV');
      await tap(t, 'Preview');
      reply = (_) async => throw const AuthFailure();
      await tap(t, 'Confirm');
      expect(find.text('Choose CSV'), findsNothing);
      expect(find.text('Confirm'), findsNothing);
      reply = (_) async => throw const AuthFailure(409);
      await tap(t, 'Try again');
      expect(posts[2].bytes, posts[1].bytes);
      expect(find.text('Try again'), findsNothing);
      expect(find.textContaining('conflict'), findsOneWidget);
      expect(saved, isFalse);
    },
  );
  testWidgets('late selection after dismissal cannot upload', (t) async {
    final future = Completer<List<int>?>();
    pick = () => future.future;
    await start(t);
    await t.tap(find.text('Choose CSV'));
    await t.pump();
    await t.pumpWidget(const SizedBox());
    draft.dispose();
    future.complete(utf8.encode(csv));
    await t.pumpAndSettle();
    expect(posts, isEmpty);
    expect(t.takeException(), isNull);
  });
}
