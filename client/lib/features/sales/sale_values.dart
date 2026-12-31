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

abstract interface class SaleRequest {
  String get id;
  BigInt get total;
  BigInt get cashCents;
  BigInt get mpesaCents;
}
