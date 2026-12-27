import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/shell/format.dart';
import 'package:ideal_invention/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  for (final lang in ['en', 'sw']) {
    testWidgets('format cents and Nairobi rollover in $lang', (t) async {
      await t.pumpWidget(
        MaterialApp(
          locale: Locale(lang),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          home: const SizedBox.shrink(key: ValueKey('home')),
        ),
      );
      await t.pumpAndSettle();
      final context = t.element(find.byKey(const ValueKey('home')));
      final display = ShopFormat.of(context);
      for (final entry in const {
        0: 'KES 0.00',
        1: 'KES 0.01',
        -1: 'KES -0.01',
        101: 'KES 1.01',
        5000: 'KES 50.00',
        123456789: 'KES 1,234,567.89',
        -100000: 'KES -1,000.00',
        9007199254740991: 'KES 90,071,992,547,409.91',
      }.entries) {
        expect(display.kes(entry.key), entry.value);
      }
      if (!kIsWeb) {
        expect(
          display.kes(int.parse('-9223372036854775808')),
          'KES -92,233,720,368,547,758.08',
        );
      }
      final local = MaterialLocalizations.of(context);
      expect(
        display.timestamp(DateTime.utc(2026, 12, 31, 20, 59, 59)),
        '${local.formatMediumDate(DateTime.utc(2026, 12, 31))} · 23:59:59',
      );
      expect(
        display.timestamp(DateTime.utc(2026, 12, 31, 21)),
        '${local.formatMediumDate(DateTime.utc(2027, 1, 1))} · 00:00:00',
      );
      expect(
        display.timestamp(DateTime.utc(2024, 2, 28, 21, 5, 8)),
        '${local.formatMediumDate(DateTime.utc(2024, 2, 29))} · 00:05:08',
      );
      expect(() => display.timestamp(DateTime(2026)), throwsArgumentError);
    });
  }
}
