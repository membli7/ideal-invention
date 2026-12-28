import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/ean_reader.dart';

/// Independently specified bar modules, including guards and parity.
const long =
    '101'
    '0001101'
    '0100111'
    '0101111'
    '0111101'
    '0001001'
    '0110011'
    '01010'
    '1000010'
    '1000010'
    '1000010'
    '1110100'
    '1000010'
    '1100110'
    '101';
const short =
    '101'
    '0001011'
    '0101111'
    '0111101'
    '0110111'
    '01010'
    '1001110'
    '1110010'
    '1000100'
    '1011100'
    '101';

Uint8List scan(String bits, {int unit = 4, int dark = 24, int light = 205}) =>
    Uint8List.fromList([
      for (final v in ('00000000000' + bits + '00000000000').split(''))
        for (int i = 0; i < unit; i++) (v == '0' ? light : dark) + i,
    ]);
void main() {
  test('EAN-13, EAN-8, mirrored and varying scale and contrast', () {
    for (final unit in [2, 3, 5, 7]) {
      for (final (bits, expected) in [
        (long, '4006381333931'),
        (short, '96385074'),
      ]) {
        final sample = scan(bits, unit: unit, dark: 75, light: 160);
        expect(readEan(sample), expected);
        expect(readEan(Uint8List.fromList(sample.reversed.toList())), expected);
      }
    }
  });
  test('reject incorrect check digit, cropped guards and low contrast', () {
    expect(
      readEan(
        scan(long.replaceRange(long.length - 10, long.length - 3, '1110010')),
      ),
      isNull,
    );
    expect(readEan(scan(short.substring(3))), isNull);
    expect(readEan(scan(short, dark: 90, light: 95)), isNull);
    expect(readEan(Uint8List(1920)), isNull);
    expect(readEan(Uint8List(0)), isNull);
  });
  test(
    'frame buffers honor row padding, camera rotation and channel stride',
    () {
      final line = scan(long);
      for (final step in [1, 4]) {
        for (final vertical in [false, true]) {
          final w = vertical ? 160 : line.length,
              h = vertical ? line.length : 160;
          final row = step * w + 16;
          final data = Uint8List(row * h);
          for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
              data[y * row + x * step + (step == 4 ? 1 : 0)] =
                  line[vertical ? y : x];
            }
          expect(scanFrame(data, w, h, row, step), '4006381333931');
          expect(scanFrame(data.sublist(0, 20), w, h, row, step), isNull);
        }
      }
    },
  );

  test('competing labels must never choose a product by scan order', () {
    final a = scan(long), b = scan(short);
    expect(readEan(Uint8List.fromList([...a, ...b])), isNull);
    expect(readEan(Uint8List.fromList([...b, ...a])), isNull);
    final frame = Uint8List(a.length * 120)..fillRange(0, a.length * 120, 235);
    void put(int y, Uint8List line) =>
        frame.setRange(y * a.length, y * a.length + line.length, line);
    put(60, a);
    expect(scanFrame(frame, a.length, 120, a.length, 1), isNull);
    put(50, a);
    expect(scanFrame(frame, a.length, 120, a.length, 1), '4006381333931');
    put(70, b);
    put(80, b);
    expect(scanFrame(frame, a.length, 120, a.length, 1), isNull);
  });
}
