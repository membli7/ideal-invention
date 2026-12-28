import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/photo_picker.dart';
import 'package:ideal_invention/features/catalog/jpeg_bounds.dart';

import 'support/jpeg.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('ke.shop.ideal_invention/photo');
  late Future<Uint8List?> Function() respond;
  setUp(() {
    binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      expect(call.method, 'choose');
      return respond();
    });
  });
  tearDown(
    () =>
        binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null),
  );
  test(
    'check JPEG dimensions before processing and reject malformed headers',
    () {
      final jpeg = markedJpeg();
      expect(jpegSize(jpeg), (32, 20));
      for (final data in [
        Uint8List(0),
        Uint8List.fromList([255, 216, 255, 224, 0, 0, 255, 217]),
        jpeg.sublist(0, 100),
        Uint8List.fromList([
          255,
          216,
          255,
          192,
          0,
          11,
          8,
          255,
          255,
          255,
          255,
          1,
          1,
          17,
          0,
          255,
          217,
        ]),
      ]) {
        expect(() => jpegSize(data), throwsFormatException);
      }
    },
  );
  test('cancellation and platform size errors', () async {
    respond = () async => null;
    expect(await choosePhoto(), isNull);
    respond = () async => throw PlatformException(code: 'too_large');
    await expectLater(
      choosePhoto(),
      throwsA(isA<PhotoPickFailure>().having((e) => e.oversized, 'size', true)),
    );
  });
  test('only bounded jpeg replies reach review', () async {
    respond = () async => markedJpeg();
    expect(await choosePhoto(), markedJpeg());
    for (final value in [Uint8List(6), Uint8List(2097153)]) {
      respond = () async => value;
      await expectLater(choosePhoto(), throwsA(isA<PhotoPickFailure>()));
    }
  });
}
