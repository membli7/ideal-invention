import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

import 'csv_picker_web.dart';
import 'jpeg_bounds.dart';
import 'photo_pick_failure.dart';

@JS('createImageBitmap')
external JSPromise<_Bitmap> _decode(LocalFile file);

@JS('document.createElement')
external _Canvas _create(String name);

extension type _Bitmap(JSObject _) implements JSObject {
  external int get width;
  external int get height;
  external void close();
}

extension type _Canvas(JSObject _) implements JSObject {
  external set width(int width);
  external set height(int height);
  external _Context? getContext(String which);
  external void toBlob(JSFunction callback, String type);
}

extension type _Context(JSObject _) implements JSObject {
  external void drawImage(
    _Bitmap bitmap,
    int left,
    int top,
    int width,
    int height,
  );
}

Future<Uint8List?> pickJpeg() async {
  final file = await chooseLocalFile('image/jpeg');
  if (file == null) return null;
  if (file.size > 8 * 1024 * 1024)
    throw const PhotoPickFailure(oversized: true);
  jpegSize((await file.arrayBuffer().toDart).toDart.asUint8List());
  // The browser applies EXIF orientation by default. Only canvas pixels
  // are exported, never the original metadata or the selected file name.
  final image = await _decode(file).toDart;
  try {
    final w = image.width, h = image.height;
    if (w <= 0 || h <= 0 || w > 8192 || h > 8192 || w * h > 16777216)
      throw const FormatException();
    final longest = w > h ? w : h;
    int fit(int n) =>
        longest <= 1024 ? n : (n * 1024 ~/ longest).clamp(1, 1024);
    final canvas = _create('canvas')
      ..width = fit(w)
      ..height = fit(h);
    canvas.getContext('2d')!.drawImage(image, 0, 0, fit(w), fit(h));
    final result = Completer<LocalFile?>();
    canvas.toBlob(
      ((LocalFile? value) => result.complete(value)).toJS,
      'image/jpeg',
    );
    final encoded = await result.future;
    if (encoded == null) throw const FormatException();
    return (await encoded.arrayBuffer().toDart).toDart.asUint8List();
  } finally {
    image.close();
  }
}
