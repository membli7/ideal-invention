final saleShopId = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
);
final _kes = RegExp(r'^(0|[1-9][0-9]{0,16})(?:\.([0-9]{1,2}))?$');
final maxSaleCents = BigInt.parse('9223372036854775807');

BigInt positiveCents(String raw) {
  final match = _kes.firstMatch(raw);
  if (match == null) throw const FormatException();
  final cents = BigInt.parse(match[1]! + (match[2] ?? '').padRight(2, '0'));
  if (cents <= BigInt.zero || cents > maxSaleCents)
    throw const FormatException();
  return cents;
}

BigInt nonnegativeCents(String raw) =>
    const {'0', '0.0', '0.00'}.contains(raw) ? BigInt.zero : positiveCents(raw);

abstract interface class SaleRequest {
  String get id;
  BigInt get total;
  BigInt get cashCents;
  BigInt get mpesaCents;
  BigInt get creditCents;
}

final _quantity = RegExp(r'^(0|[1-9][0-9]{0,12})(?:\.([0-9]{1,3}))?$');

BigInt saleQuantity(String quantity) {
  final match = _quantity.firstMatch(quantity);
  if (match == null) throw const FormatException();
  final units = BigInt.parse(match[1]! + (match[2] ?? '').padRight(3, '0'));
  if (units <= BigInt.zero || units > BigInt.from(9007199254740991)) {
    throw const FormatException();
  }
  return units;
}
