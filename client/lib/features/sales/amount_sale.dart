import 'package:uuid/uuid.dart';

import 'sale_values.dart';

/// Retain this immutable request while the outcome of a sale is uncertain.
final class AmountSale implements SaleRequest {
  factory AmountSale.cash(String shop, String amount) {
    final total = positiveCents(amount);
    return AmountSale._(shop, total, total);
  }
  factory AmountSale.mpesa(String shop, String amount) =>
      AmountSale._(shop, positiveCents(amount), BigInt.zero);

  factory AmountSale.split(String shop, String amount, String cashPart) {
    final total = positiveCents(amount);
    final notes = positiveCents(cashPart);
    if (notes >= total) throw const FormatException();
    return AmountSale._(shop, total, notes);
  }

  AmountSale._(this.shop, this.total, this.cashCents) {
    if (!saleShopId.hasMatch(shop)) throw ArgumentError();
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
