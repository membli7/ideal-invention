import '../accounts/login_challenge.dart';
import 'deliveries.dart';
import 'stock_page.dart';

final _quantity = RegExp(r'^(0|[1-9][0-9]{0,12})(?:\.([0-9]{1,3}))?$');

final class CountLine {
  const CountLine._(
    this.product,
    this.nameEn,
    this.nameSw,
    this.unit,
    this.expected,
  );
  final String product, nameEn, nameSw, unit;
  final int expected;

  int _parse(String raw) {
    final match = _quantity.firstMatch(raw);
    if (match == null) throw const FormatException();
    final value = BigInt.parse(match[1]! + (match[2] ?? '').padRight(3, '0'));
    if (value != BigInt.from(expected)) throw const FormatException();
    return expected;
  }
}

final class DeliveryCounts {
  const DeliveryCounts._(this._delivery, this.lines);
  final Delivery _delivery;
  final List<CountLine> lines;

  /// Keep only assigned names. Resolve against the active attendant projection
  /// and stop as soon as every line has been matched.
  static Future<DeliveryCounts> resolve(
    Delivery delivery,
    Future<StockPage> Function(StockQuery) load,
  ) async {
    if (delivery.confirmedByMe) throw const AuthFailure();
    final wanted = {for (final line in delivery.items) line.product: line};
    final found = <String, CountLine>{};
    String? cursor;
    String? previous;
    do {
      final page = await load(
        StockQuery(delivery.shopId, owner: false, cursor: cursor),
      );
      for (final item in page.stock) {
        // Stock is ordered by UUID. Require forward progress even if a
        // server returns different cursors for the same page.
        if (item.shopId != delivery.shopId ||
            item.sequence != null ||
            (previous != null && previous.compareTo(item.id) >= 0))
          throw const AuthFailure();
        previous = item.id;
        final line = wanted[item.id];
        if (line == null) continue;
        if (item.unit != line.unit) throw const AuthFailure();
        found[item.id] = CountLine._(
          item.id,
          item.nameEn,
          item.nameSw,
          item.unit,
          line.thousandths,
        );
      }
      if (found.length == wanted.length) {
        return DeliveryCounts._(
          delivery,
          List.unmodifiable(wanted.keys.map((id) => found[id]!)),
        );
      }
      cursor = page.next;
    } while (cursor != null);
    throw const AuthFailure();
  }

  DeliveryReceipt review(List<String> raw) {
    if (raw.length != lines.length) throw const FormatException();
    return _delivery.confirm({
      for (final (index, line) in lines.indexed)
        line.product: line._parse(raw[index]),
    });
  }
}
