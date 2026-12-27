/// Render signed whole cents without rounding or a floating point conversion.
String formatCents(int cents) {
  const web = bool.fromEnvironment('dart.library.js_interop');
  // Web integers outside this interval can already have lost a cent.
  if (web && (cents < -9007199254740991 || cents > 9007199254740991)) {
    throw RangeError('Unsafe web integer');
  }
  // Both supported locales group thousands with commas. Split the digits
  // directly so even the minimum signed integer needs no absolute value.
  final negative = cents < 0;
  final digits = cents.toString().substring(negative ? 1 : 0).padLeft(3, '0');
  final point = digits.length - 2;
  final amount = StringBuffer(negative ? '-' : '');
  for (var i = 0; i < point; i++) {
    if (i > 0 && (point - i) % 3 == 0) amount.write(',');
    amount.write(digits[i]);
  }
  amount.write('.');
  amount.write(digits.substring(point));
  return amount.toString();
}
