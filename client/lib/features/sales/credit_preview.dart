import 'dart:convert';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'receipt.dart';
import 'sale_values.dart';

typedef PreviewLoader = Future<CreditPreview> Function(PreviewQuery);

final class PreviewQuery {
  PreviewQuery(this.receipt, this.line, String quantity)
    : units = saleQuantity(quantity) {
    if (receipt.credit == BigInt.zero ||
        receipt.lines?.contains(line) != true ||
        units > BigInt.from(line.thousandths))
      throw const FormatException();
  }

  final SaleReceipt receipt;
  final ReceiptLine line;
  final BigInt units;

  Future<CreditPreview> read(http.Client client, Uri origin, {String? access}) {
    final ref = receipt.source;
    return readPage(
      client,
      origin,
      path:
          '/shops/${ref.shop}/sales/receipts/${ref.id}/return-preview/${line.product}',
      filters: {'quantity_thousandths': units.toString()},
      cursor: null,
      access: access,
      limit: 2048,
      decode: (raw, _, _) => _decode(jsonDecode(utf8.decode(raw))),
    );
  }

  CreditPreview _decode(Object? value) {
    if (value is! Map<String, dynamic> ||
        value.length != 7 ||
        value['sale_id'] != receipt.source.id ||
        value['product_id'] != line.product ||
        value['quantity_thousandths'] != units.toString())
      throw const AuthFailure();
    BigInt cents(String key) {
      final s = value[key];
      if (s is! String || !RegExp(r'^(0|[1-9][0-9]{0,18})$').hasMatch(s))
        throw const AuthFailure();
      final n = BigInt.parse(s);
      if (n > maxSaleCents) throw const AuthFailure();
      return n;
    }

    final debt = cents('debt_reduction_cents'), payout = cents('refund_cents');
    final cash = cents('cash_limit_cents'), mobile = cents('mpesa_limit_cents');
    final sold = BigInt.from(line.thousandths);
    final numerator = line.revenue * units;
    final total = debt + payout;
    if (debt > receipt.credit ||
        cash > receipt.cash ||
        mobile > receipt.mpesa ||
        cash > payout ||
        mobile > payout ||
        cash + mobile < payout ||
        total < numerator ~/ sold ||
        total > (numerator + sold - BigInt.one) ~/ sold) {
      throw const AuthFailure();
    }
    return CreditPreview._(this, debt, payout, cash, mobile);
  }
}

final class CreditPreview {
  const CreditPreview._(
    this.query,
    this.debt,
    this.payout,
    this.cashLimit,
    this.mpesaLimit,
  );
  final PreviewQuery query;
  final BigInt debt, payout, cashLimit, mpesaLimit;
}
