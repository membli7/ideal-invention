String showQuantity(int thousandths, String unit) {
  final digits = thousandths.abs().toString().padLeft(4, '0');
  final point = digits.length - 3;
  final whole = digits.substring(0, point);
  final fraction = digits.substring(point);
  final sign = thousandths < 0 ? '-' : '';
  return '$sign$whole.$fraction $unit';
}
