import 'dart:convert';

import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import 'stock_page.dart';

enum AdjustmentReason { count, damage, theft, expiry }

final _quantity = RegExp(r'^(0|[1-9][0-9]{0,12})(?:\.([0-9]{1,3}))?$');

/// One immutable operation per review. Retry the same ID after an uncertain reply.
final class Adjustment {
  Adjustment._(this.path, this.id, this.after, Map<String, String> fields)
    : data = Map.unmodifiable(fields);
  final String path, id;
  final int after;
  final Map<String, String> data;

  factory Adjustment(StockItem item, AdjustmentReason reason, String input) {
    final sequence = item.sequence;
    final match = _quantity.firstMatch(input);
    if (sequence == null ||
        sequence == '9223372036854775807' ||
        match == null) {
      throw const FormatException();
    }
    final amount = BigInt.parse(match[1]! + (match[2] ?? '').padRight(3, '0'));
    final max = BigInt.from(9007199254740991);
    final count = reason == AdjustmentReason.count;
    final result = count
        ? amount
        : BigInt.from(item.quantityThousandths) - amount;
    if ((!count && amount == BigInt.zero) ||
        amount > max ||
        result.abs() > max) {
      throw const FormatException();
    }
    final id = const Uuid().v4();
    return Adjustment._(
      '/shops/${item.shopId}/adjustments',
      id,
      result.toInt(),
      {
        'request_id': id,
        'product_id': item.id,
        'sequence': sequence,
        'unit': item.unit,
        'quantity_thousandths': amount.toString(),
        'reason': reason.name,
      },
    );
  }

  void confirm(List<int> bytes) {
    if (bytes.length > 1024) throw const AuthFailure();
    final Object? value = jsonDecode(utf8.decode(bytes));
    if (value case {'id': String key} when value.length == 1 && key == id)
      return;
    throw const AuthFailure();
  }
}
