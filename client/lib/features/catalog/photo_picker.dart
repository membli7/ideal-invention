import 'package:flutter/services.dart';

import 'jpeg_bounds.dart';
import 'photo_pick_failure.dart';
import 'photo_picker_android.dart'
    if (dart.library.js_interop) 'photo_picker_web.dart';
import 'photo_write.dart';

export 'photo_pick_failure.dart';

Future<Uint8List?> choosePhoto() async {
  try {
    final bytes = await pickJpeg().timeout(const Duration(minutes: 5));
    if (bytes == null) return null;
    if (bytes.length > PhotoWrite.maxBytes)
      throw const PhotoPickFailure(oversized: true);
    final (w, h) = jpegSize(bytes);
    if (w > 1024 || h > 1024) throw const PhotoPickFailure(oversized: true);
    return bytes;
  } on PhotoPickFailure {
    rethrow;
  } on PlatformException catch (e) {
    throw PhotoPickFailure(oversized: e.code == 'too_large');
  } catch (_) {
    throw const PhotoPickFailure();
  }
}
