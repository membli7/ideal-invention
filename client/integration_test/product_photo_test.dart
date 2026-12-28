import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ideal_invention/features/catalog/jpeg_bounds.dart';
import 'package:integration_test/integration_test.dart';

import '../test/support/jpeg.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'Android re-encodes pixels after EXIF rotation and removes private fields',
    (_) async {
      const channel = MethodChannel('ke.shop.ideal_invention/photo');
      final output = await channel.invokeMethod<Uint8List>(
        'prepare',
        markedJpeg(),
      );
      expect(jpegSize(output!), (20, 32));
      expect(latin1.decode(output), isNot(contains('private')));
      expect(latin1.decode(output), isNot(contains('Exif')));
      await expectLater(
        channel.invokeMethod<Uint8List>('prepare', Uint8List(20)),
        throwsA(isA<PlatformException>()),
      );
    },
  );
}
