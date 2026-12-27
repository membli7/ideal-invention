import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import 'cents.dart';

/// Display only. Stored amounts stay in cents and timestamps stay in UTC.
final class ShopFormat {
  ShopFormat.of(BuildContext context)
    : _labels = AppLocalizations.of(context)!,
      _dates = MaterialLocalizations.of(context);

  final AppLocalizations _labels;
  final MaterialLocalizations _dates;

  String kes(int cents) => _labels.kesAmount(formatCents(cents));

  /// Current shop records and recent sign-ins use Nairobi time (UTC+03).
  String timestamp(DateTime utc) {
    if (!utc.isUtc) throw ArgumentError('UTC required');
    final time = utc.add(const Duration(hours: 3));
    final day = _dates.formatMediumDate(time);
    final hour = time.hour.toString().padLeft(2, '0');
    final minute = time.minute.toString().padLeft(2, '0');
    final second = time.second.toString().padLeft(2, '0');
    return '$day · $hour:$minute:$second';
  }
}
