import 'dart:convert';

import 'package:uuid/uuid.dart';

import '../catalog/product_page.dart';
import 'amount_sale.dart';
import 'sale_values.dart';

/// A local quote only. The server prices the basket again under lock.
final class SaleLine {
  SaleLine(this.product, String quantity, {String discount = '0'}) {
    final units = saleQuantity(quantity);
    thousandths = units.toInt();
    final gross =
        (BigInt.from(product.sellPriceCents) * units + BigInt.from(500)) ~/
        BigInt.from(1000);
    discountCents = const {'0', '0.0', '0.00'}.contains(discount)
        ? BigInt.zero
        : positiveCents(discount);
    if (gross > maxSaleCents ||
        discountCents > gross ||
        (discountCents > BigInt.zero && product.version == null)) {
      throw const FormatException();
    }
    total = gross - discountCents;
  }

  /// A repeated tap adds one unit, keeping a fixed whole-line discount.
  SaleLine addUnit(ProductSummary current) {
    if (current.id != product.id ||
        current.unit != product.unit ||
        current.sellPriceCents != product.sellPriceCents ||
        thousandths > 9007199254740991 - 1000) {
      throw const FormatException();
    }
    String decimal(String digits, int scale) {
      final padded = digits.padLeft(scale + 1, '0');
      final point = padded.length - scale;
      return '${padded.substring(0, point)}.${padded.substring(point)}';
    }

    return SaleLine(
      current,
      decimal((thousandths + 1000).toString(), 3),
      discount: decimal(discountCents.toString(), 2),
    );
  }

  final ProductSummary product;
  late final int thousandths;
  late final BigInt total, discountCents;

  Map<String, String> _encode() => Map.unmodifiable({
    'product_id': product.id,
    'unit': product.unit,
    'quantity_thousandths': thousandths.toString(),
    'discount_cents': discountCents.toString(),
  });
}

/// Keep this exact payload for a retry, even if the catalog has changed.
final class ItemSale implements SaleRequest {
  ItemSale.cash(String shop, List<SaleLine> lines) : this._(shop, lines, null);
  ItemSale.mpesa(String shop, List<SaleLine> lines)
    : this._(shop, lines, BigInt.zero);
  ItemSale.split(String shop, List<SaleLine> lines, String cashPart)
    : this._(shop, lines, positiveCents(cashPart));

  ItemSale.credit(
    String shop,
    List<SaleLine> lines,
    String customerId,
    CreditDraft draft,
  ) : this._(
        shop,
        lines,
        draft.cashCents,
        customerId: customerId,
        draft: draft,
      );

  ItemSale._(
    this.shop,
    List<SaleLine> lines,
    BigInt? notes, {
    String? customerId,
    CreditDraft? draft,
  }) {
    if (!saleShopId.hasMatch(shop)) throw ArgumentError();
    if (lines.isEmpty || lines.length > 100) throw const FormatException();
    final seen = <String>{};
    var sum = BigInt.zero;
    for (final line in lines) {
      if (!seen.add(line.product.id)) throw const FormatException();
      sum += line.total;
    }
    if (sum <= BigInt.zero ||
        sum > maxSaleCents ||
        (notes != null && notes >= sum)) {
      throw const FormatException();
    }
    if ((customerId == null) != (draft == null) ||
        (customerId != null && !saleShopId.hasMatch(customerId)) ||
        (draft != null &&
            (draft.total != sum ||
                lines.any((line) => line.product.version == null)))) {
      throw const FormatException();
    }
    total = sum;
    creditCents = draft?.unpaid ?? BigInt.zero;
    cashCents = notes ?? total;
    data = Map.unmodifiable({
      'request_id': id,
      'cash_cents': cashCents.toString(),
      'mpesa_cents': mpesaCents.toString(),
      if (customerId != null) ...{
        'customer_id': customerId,
        'credit_cents': creditCents.toString(),
      },
      'lines': List<Map<String, String>>.unmodifiable(
        lines.map((row) => row._encode()),
      ),
    });
    if (utf8.encode(jsonEncode(data)).length > 65536)
      throw const FormatException();
  }
  final String shop;
  final String id = const Uuid().v4();
  late final BigInt total, cashCents, creditCents;
  BigInt get mpesaCents => total - cashCents - creditCents;
  late final Map<String, Object> data;
  String get path => '/shops/$shop/sales/items';
}
