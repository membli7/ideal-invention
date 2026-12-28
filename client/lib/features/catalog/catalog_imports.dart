import 'dart:convert';

import '../accounts/login_challenge.dart';
import 'product_import.dart';

/// Only these two fixed POST shapes may use the larger transport limits.
final class CatalogUpload {
  CatalogUpload._(this.path, this.bytes, {required this.confirm});
  final String path;
  final List<int> bytes;
  final bool confirm;
  String get media => confirm ? 'application/json' : 'text/csv; charset=utf-8';
  int get limit => confirm ? 16384 : ProductPreview.maxReplyBytes;
  int get status => confirm ? 201 : 200;
}

typedef _Send = Future<List<int>> Function(CatalogUpload);

final class CatalogImports {
  const CatalogImports(this._send);
  final _Send _send;
  static final _shop = RegExp(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
  );

  Future<ReviewedCsv> preview(String shopId, List<int> input) async {
    if (!_shop.hasMatch(shopId) ||
        input.isEmpty ||
        input.length > ProductPreview.maxFileBytes)
      throw const AuthFailure();
    final file = List<int>.unmodifiable(input);
    final base = '/shops/$shopId/products/import';
    try {
      if (file.contains(0) || utf8.decode(file).isEmpty)
        throw const AuthFailure();
      final reply = await _send(
        CatalogUpload._('$base/preview', file, confirm: false),
      );
      return ReviewedCsv._(ProductPreview.decode(file, reply), _send, base);
    } on FormatException {
      throw const AuthFailure();
    }
  }
}

/// Bind a confirmation to the original shop and transport.
final class ReviewedCsv {
  ReviewedCsv._(this.preview, this._send, this._base);
  final ProductPreview preview;
  final _Send _send;
  final String _base;

  Future<void> confirm() async {
    if (!preview.canConfirm) throw const AuthFailure();
    final body = utf8.encode(jsonEncode(preview.confirmBody()));
    if (body.length > 524288) throw const AuthFailure();
    try {
      final result = await _send(
        CatalogUpload._('$_base/confirm', body, confirm: true),
      );
      preview.verify(result);
    } on FormatException {
      throw const AuthFailure();
    }
  }
}
