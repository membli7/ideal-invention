import 'dart:typed_data';

/// Inspect baseline and progressive JPEG frame dimensions before browser
/// decoding. This is a resource limit, not a substitute for server validation.
(int, int) jpegSize(Uint8List bytes) {
  final end = bytes.length - 2;
  if (end < 4 ||
      bytes[0] != 255 ||
      bytes[1] != 216 ||
      bytes[end] != 255 ||
      bytes[end + 1] != 217)
    throw const FormatException();
  final data = ByteData.sublistView(bytes);
  int i = 2;
  while (i + 4 <= end) {
    if (bytes[i++] != 255) break;
    while (i < end && bytes[i] == 255) {
      i++;
    }
    if (i + 3 > end) break;
    final tag = bytes[i++];
    final length = data.getUint16(i);
    if (length < 2 || length > end - i || tag == 218 || tag == 217) break;
    if (tag == 192 || tag == 194) {
      if (length < 11 || bytes[i + 2] != 8 || length != 8 + 3 * bytes[i + 7])
        break;
      final h = data.getUint16(i + 3), w = data.getUint16(i + 5);
      if (w < 1 || h < 1 || w > 8192 || h > 8192 || w * h > 16777216) break;
      return (w, h);
    }
    i += length;
  }
  throw const FormatException();
}
