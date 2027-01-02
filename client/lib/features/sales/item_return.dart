import 'package:uuid/uuid.dart';

import 'credit_preview.dart';
import 'receipt.dart';
import 'sale_values.dart';

enum Disposition { resalable, discarded }

/// Retain the exact request until its acknowledgment is confirmed.
final class ItemReturn {
  ItemReturn(
    SaleReceipt receipt,
    ReceiptLine line,
    Disposition disposition, {
    required String quantity,
    required String cash,
    required String mpesa,
    CreditPreview? preview,
  }) {
    if (receipt.lines?.contains(line) != true) throw const FormatException();
    final units = saleQuantity(quantity);
    final sold = BigInt.from(line.thousandths);
    final notes = nonnegativeCents(cash), mobile = nonnegativeCents(mpesa);
    if ((receipt.credit > BigInt.zero) != (preview != null))
      throw const FormatException();
    if (preview != null &&
        (preview.query.receipt != receipt ||
            preview.query.line != line ||
            preview.query.units != units ||
            notes > preview.cashLimit ||
            mobile > preview.mpesaLimit ||
            notes + mobile != preview.payout))
      throw const FormatException();
    final total = notes + mobile + (preview?.debt ?? BigInt.zero);
    // The difference of two cumulative allocations is either the floor
    // or ceiling of this share. Only the server knows which applies.
    final numerator = line.revenue * units;
    if (units > sold ||
        notes > receipt.cash ||
        mobile > receipt.mpesa ||
        total < numerator ~/ sold ||
        total > (numerator + sold - BigInt.one) ~/ sold) {
      throw const FormatException();
    }
    thousandths = units.toInt();
    refundCents = total;
    path = '/shops/${receipt.source.shop}/sales/returns';
    data = Map.unmodifiable({
      'request_id': id,
      'sale_id': receipt.source.id,
      'product_id': line.product,
      'quantity_thousandths': units.toString(),
      'cash_cents': notes.toString(),
      'mpesa_cents': mobile.toString(),
      'disposition': disposition.name,
      if (preview != null) 'debt_reduction_cents': preview.debt.toString(),
    });
  }

  final String id = const Uuid().v4();
  late final int thousandths;
  late final BigInt refundCents;
  late final String path;
  late final Map<String, String> data;
}
