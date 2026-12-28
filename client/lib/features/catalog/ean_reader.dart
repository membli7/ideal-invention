import 'dart:typed_data';

// GS1 General Specifications 26.0, EAN/UPC symbol characters and parity.
// Run widths in modules. Set C uses A widths with inverted colours.
// Set B uses the reversed widths.
const _digits = [3211, 2221, 2122, 1411, 1132, 1231, 1114, 1312, 1213, 3112];
const _parity = [
  'AAAAAA',
  'AABABB',
  'AABBAB',
  'AABBBA',
  'ABAABB',
  'ABBAAB',
  'ABBBAA',
  'ABABAB',
  'ABABBA',
  'ABBABA',
];

String? _candidate(List<int> runs, int start, int half) {
  final center = start + 3 + half * 4;
  final end = center + 5 + half * 4;
  if (end + 3 >= runs.length) return null;
  final guard = runs[start] + runs[start + 1] + runs[start + 2];
  if (guard < 5 ||
      runs[start - 1] * 3 < guard * 4 ||
      runs[end + 3] * 3 < guard * 4)
    return null;
  for (final pos in [start, center, end]) {
    for (int i = 0; i < (pos == center ? 5 : 3); i++) {
      final size = runs[pos + i] * 3;
      if (size * 2 < guard || size * 2 > 3 * guard) return null;
    }
  }
  final digits = <int>[];
  var parity = '';
  for (int k = 0; k < 2 * half; k++) {
    final p = start + 3 + k * 4 + (k >= half ? 5 : 0);
    final total = runs[p] + runs[p + 1] + runs[p + 2] + runs[p + 3];
    if (total * 3 < guard * 4 || total * 3 > guard * 11) return null;
    int forward = 0, reverse = 0, scale = 1;
    for (int j = 0; j < 4; j++) {
      final modules = (runs[p + j] * 7 + total ~/ 2) ~/ total;
      if (modules < 1 || modules > 4) return null;
      forward = 10 * forward + modules;
      reverse += scale * modules;
      scale *= 10;
    }
    var digit = _digits.indexOf(forward);
    if (k < half && digit == -1 && half == 6) {
      digit = _digits.indexOf(reverse);
      parity += 'B';
    } else if (k < half) {
      parity += 'A';
    }
    if (digit < 0) return null;
    digits.add(digit);
  }
  if (half == 6) {
    final first = _parity.indexOf(parity);
    if (first < 0) return null;
    digits.insert(0, first);
  }
  int sum = 0;
  for (int i = 0; i < digits.length; i++) {
    sum += digits[digits.length - 1 - i] * (i.isOdd ? 3 : 1);
  }
  return sum % 10 == 0 ? digits.join() : null;
}

/// One high-contrast scan line. Require quiet space at each end, normal
/// and centre guards, valid digit parity and a correct GS1 check digit.
String? readEan(Uint8List line) => _labels(line).singleOrNull;

Set<String> _labels(Uint8List line) {
  final labels = <String>{};
  if (line.length < 120 || line.length > 4096) return labels;
  int low = 255, high = 0;
  for (final v in line) {
    if (v < low) low = v;
    if (v > high) high = v;
  }
  if (high - low < 40) return labels;
  final threshold = (low + high) ~/ 2;
  final counts = <int>[0];
  for (final v in line) {
    final dark = v < threshold;
    if (dark != counts.length.isEven) counts.add(0);
    counts.last++;
  }
  if (counts.length.isEven) counts.add(0);
  for (final runs in [counts, counts.reversed.toList()]) {
    for (int i = 1; i + 43 < runs.length; i += 2) {
      final code = _candidate(runs, i, 6) ?? _candidate(runs, i, 4);
      if (code != null) labels.add(code);
      if (labels.length > 1) return labels;
    }
  }
  return labels;
}

/// Sample across both axes to accommodate landscape camera sensors.
/// Android supplies Y; web supplies RGBA, where green approximates luminance.
String? scanFrame(
  Uint8List pixels,
  int width,
  int height,
  int stride,
  int step,
) {
  if (width < 1 ||
      height < 1 ||
      width > 4096 ||
      height > 4096 ||
      (step != 1 && step != 4) ||
      stride < width * step ||
      pixels.length < stride * (height - 1) + width * step)
    return null;
  // Do not choose between competing labels by scan order.
  String? candidate;
  int matches = 0;
  for (final vertical in [false, true]) {
    final length = vertical ? height : width;
    final across = vertical ? width : height;
    if (across < 12) continue;
    final line = Uint8List(length);
    for (final offset in [6, 5, 7, 4, 8]) {
      final base =
          across * offset ~/ 12 * (vertical ? step : stride) +
          (step == 4 ? 1 : 0);
      for (int i = 0; i < length; i++) {
        line[i] = pixels[base + i * (vertical ? stride : step)];
      }
      final labels = _labels(line);
      if (labels.isEmpty) continue;
      if (labels.length > 1) return null;
      candidate ??= labels.single;
      if (labels.single != candidate) return null;
      matches++;
    }
  }
  return matches >= 2 ? candidate : null;
}
