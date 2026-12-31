import 'package:uuid/uuid.dart';

final _shop = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
);
final _kes = RegExp(r'^(0|[1-9][0-9]{0,16})(?:\.([0-9]{1,2}))?$');
final _maximum = BigInt.parse('9223372036854775807');

BigInt _positiveCents(String raw) {
  final match = _kes.firstMatch(raw);
  if (match == null) throw const FormatException();
  final cents = BigInt.parse(match[1]! + (match[2] ?? '').padRight(2, '0'));
  if (cents <= BigInt.zero || cents > _maximum) throw const FormatException();
  return cents;
}

/// Retain this immutable request while the outcome of a sale is uncertain.
final class AmountSale {
  factory AmountSale.cash(String shop, String amount) {
    final total = _positiveCents(amount);
    return AmountSale._(shop, total, total);
  }
  factory AmountSale.mpesa(String shop, String amount) =>
      AmountSale._(shop, _positiveCents(amount), BigInt.zero);

  factory AmountSale.split(String shop, String amount, String cashPart) {
    final total = _positiveCents(amount);
    final notes = _positiveCents(cashPart);
    if (notes >= total) throw const FormatException();
    return AmountSale._(shop, total, notes);
  }

  AmountSale._(this.shop, this.total, this.cashCents) {
    if (!_shop.hasMatch(shop)) throw ArgumentError();
    data = Map.unmodifiable({
      'request_id': id,
      'amount_cents': total.toString(),
      'cash_cents': cashCents.toString(),
      'mpesa_cents': mpesaCents.toString(),
    });
  }
  final String shop;
  final BigInt total, cashCents;
  BigInt get mpesaCents => total - cashCents;
  String get path => '/shops/$shop/sales/amount';
  final String id = const Uuid().v4();
  late final Map<String, String> data;
}
