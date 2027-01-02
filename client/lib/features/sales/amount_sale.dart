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

  factory AmountSale.credit(
    String shop,
    String amount, {
    required String customerId,
    required String cash,
    required String mpesa,
    required String credit,
  }) {
    final total = positiveCents(amount);
    final notes = nonnegativeCents(cash);
    final mobile = nonnegativeCents(mpesa);
    final unpaid = positiveCents(credit);
    if (notes + mobile + unpaid != total) throw const FormatException();
    return CreditDraft._(total, notes, unpaid).sale(shop, customerId);
  }

  AmountSale._(
    this.shop,
    this.total,
    this.cashCents, {
    BigInt? credit,
    String? customerId,
  }) : creditCents = credit ?? BigInt.zero {
    if (!saleShopId.hasMatch(shop)) throw ArgumentError();
    data = Map.unmodifiable({
      'request_id': id,
      'amount_cents': total.toString(),
      'cash_cents': cashCents.toString(),
      'mpesa_cents': mpesaCents.toString(),
      if (customerId != null) ...{
        'customer_id': customerId,
        'credit_cents': creditCents.toString(),
      },
    });
  }
  final String shop;
  final BigInt total, cashCents, creditCents;
  BigInt get mpesaCents => total - cashCents - creditCents;
  String get path => '/shops/$shop/sales/amount';
  final String id = const Uuid().v4();
  late final Map<String, String> data;
}

/// Only the two optional payment fields may be blank. Allocate an ID on
/// submission so the preview can be edited without creating a sale.
final class CreditDraft {
  const CreditDraft._(this._total, this._cash, this.unpaid);
  final BigInt _total, _cash, unpaid;

  BigInt get total => _total;
  BigInt get cashCents => _cash;

  static CreditDraft? parse(String amount, String cash, String mpesa) {
    try {
      return forTotal(positiveCents(amount), cash, mpesa);
    } on FormatException {
      return null;
    }
  }

  static CreditDraft? forTotal(BigInt total, String cash, String mpesa) {
    if (total <= BigInt.zero || total > maxSaleCents) return null;
    try {
      final notes = nonnegativeCents(cash.isEmpty ? '0' : cash);
      final mobile = nonnegativeCents(mpesa.isEmpty ? '0' : mpesa);
      final unpaid = total - notes - mobile;
      return unpaid > BigInt.zero ? CreditDraft._(total, notes, unpaid) : null;
    } on FormatException {
      return null;
    }
  }

  AmountSale sale(String shop, String customerId) {
    if (!saleShopId.hasMatch(customerId)) throw const FormatException();
    return AmountSale._(
      shop,
      _total,
      _cash,
      credit: unpaid,
      customerId: customerId,
    );
  }
}
