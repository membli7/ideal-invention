import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'product_page.dart';

final class ProductQuery {
  const ProductQuery(
    this.shopId, {
    this.term,
    this.barcode,
    this.cursor,
    this.archived = false,
  });
  final String shopId;
  final String? term, barcode, cursor;
  final bool archived;

  static final _shop = RegExp(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
  );
  static final _code = RegExp(r'^[!-~]{1,128}$');
  static final _controls = RegExp(
    r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',
  );

  Future<ProductPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    final search = term;
    final code = barcode;
    if (!_shop.hasMatch(shopId) ||
        (search != null &&
            (search.isEmpty ||
                search.trim() != search ||
                search.runes.length > 120 ||
                _controls.hasMatch(search) ||
                code != null)) ||
        (code != null && !_code.hasMatch(code))) {
      throw const AuthFailure();
    }
    return readPage(
      client,
      origin,
      path: '/shops/$shopId/products',
      filters: {
        if (search != null) 'q': search,
        if (code != null) 'barcode': code,
        if (archived) 'archived': '1',
      },
      cursor: cursor,
      access: access,
      limit: ProductPage.maxBytes,
      decode: (bytes, previous, headers) {
        final hints = headers.entries.where(
          (e) => e.key.toLowerCase() == 'x-can-manage-products',
        );
        return ProductPage.decode(
          bytes,
          previous,
          managementHint: hints.singleOrNull?.value,
        );
      },
    );
  }
}
