import 'dart:convert';
import 'dart:typed_data';

import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';

/// Freeze bytes and headers once. Only a new selection gets a fresh key.
final class PhotoWrite {
  PhotoWrite._(this.path, this.version, Uint8List data)
    : bytes = Uint8List.fromList(data).asUnmodifiableView(),
      key = const Uuid().v4();

  static final _uuid = RegExp(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
  );
  static const maxBytes = 2 * 1024 * 1024;
  final String path, key;
  final int version;
  final Uint8List bytes;

  factory PhotoWrite(String shop, String product, int version, Uint8List data) {
    if (!_uuid.hasMatch(shop) ||
        !_uuid.hasMatch(product) ||
        version < 1 ||
        version >= 9007199254740991 ||
        data.length > maxBytes ||
        data.length < 5 ||
        data.first != 255 ||
        data[1] != 216 ||
        data[data.length - 2] != 255 ||
        data.last != 217)
      throw const FormatException();
    return PhotoWrite._('/shops/$shop/products/$product/photo', version, data);
  }

  Map<String, String> get headers => {
    'content-type': 'image/jpeg',
    'idempotency-key': key,
    'x-product-version': version.toString(),
  };

  void confirm(List<int> reply) {
    try {
      final Object? result = jsonDecode(utf8.decode(reply));
      if (result case {'id': String photo, 'version': int updated}
          when result.length == 2 &&
              _uuid.hasMatch(photo) &&
              updated == version + 1)
        return;
    } on FormatException {
      throw const AuthFailure();
    }
    throw const AuthFailure();
  }
}
