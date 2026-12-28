import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';

/// Never resolve a server-provided URL with credentials. Extract just the
/// ticket and reconstruct the request from the authenticated catalog path.
final class ProductPhoto {
  const ProductPhoto(this.shopId, this.productId);
  final String shopId, productId;
  static final _uuid = RegExp(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
  );
  static final _signed = RegExp(
    r'^[A-Za-z0-9_-]+%3A[A-Za-z0-9_-]+%3A[A-Za-z0-9_-]+$',
  );

  Future<Uint8List> read(
    http.Client client,
    Uri origin, {
    required bool Function() active,
    String? access,
  }) async {
    if (!active() || !_uuid.hasMatch(shopId) || !_uuid.hasMatch(productId))
      throw const AuthFailure();
    final path = '/shops/$shopId/products/$productId/photo';
    final ticket = await readPage<String>(
      client,
      origin,
      path: path,
      cursor: null,
      access: access,
      limit: 512,
      decode: (bytes, _, _) {
        final object = jsonDecode(utf8.decode(bytes));
        final prefix = '$path?ticket=';
        if (object case {'url': String url}
            when object.length == 1 && url.startsWith(prefix)) {
          final encoded = url.substring(prefix.length);
          if (encoded.length <= 164 && _signed.hasMatch(encoded))
            return Uri.decodeQueryComponent(encoded);
        }
        throw const AuthFailure();
      },
    );
    if (!active()) throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: path,
      cursor: null,
      access: access,
      filters: {'ticket': ticket},
      limit: 512 * 1024,
      media: ReadMedia.jpeg,
      decode: (bytes, _, _) {
        if (!active() ||
            bytes.length < 5 ||
            bytes.first != 255 ||
            bytes[1] != 216 ||
            bytes[bytes.length - 2] != 255 ||
            bytes.last != 217)
          throw const AuthFailure();
        return Uint8List.fromList(bytes);
      },
    );
  }
}
