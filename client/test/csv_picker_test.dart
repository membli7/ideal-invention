import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/csv_picker.dart';

void main() {
  final messenger =
      TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger;
  const channel = MethodChannel('ke.shop.ideal_invention/csv');
  late Future<Object?> Function() next;
  setUp(() {
    messenger.setMockMethodCallHandler(channel, (call) async {
      expect(call.method, 'choose');
      expect(call.arguments, isNull);
      return next();
    });
  });
  tearDown(() => messenger.setMockMethodCallHandler(channel, null));
  test('picker returns exact bytes and distinguishes cancellation', () async {
    final file = Uint8List(131072)..fillRange(0, 131072, 65);
    next = () async => file;
    expect(await chooseCsv(), file);
    next = () async => null;
    expect(await chooseCsv(), isNull);
  });
  test('reject invalid byte lengths, NUL and invalid UTF-8', () async {
    for (final file in [
      Uint8List(0),
      Uint8List(131073),
      Uint8List.fromList([0, 65]),
      Uint8List.fromList([255]),
    ]) {
      next = () async => file;
      await expectLater(chooseCsv(), throwsA(isA<CsvPickFailure>()));
    }
  });
  test('hide diagnostics and distinguish oversized input', () async {
    for (final code in ['too_large', 'read_error']) {
      next = () async =>
          throw PlatformException(code: code, message: 'private');
      await expectLater(
        chooseCsv(),
        throwsA(
          isA<CsvPickFailure>()
              .having((e) => e.oversized, 'limit', code == 'too_large')
              .having(
                (e) => e.toString(),
                'details',
                isNot(contains('private')),
              ),
        ),
      );
    }
  });
}
