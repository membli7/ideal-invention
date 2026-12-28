import 'dart:typed_data';

import 'catalog_imports.dart';
import 'csv_workspace.dart';
import 'photo_workspace.dart';
import 'photo_write.dart';
import 'product_photo.dart';

/// Session-owned, volatile selections. Clear both on logout or role loss.
final class CatalogWorkspace {
  CatalogWorkspace(
    CatalogImports imports,
    Future<Uint8List> Function(ProductPhoto) read,
    Future<void> Function(PhotoWrite) write,
  ) : csv = CsvWorkspace(imports),
      photos = PhotoWorkspace(read: read, write: write);
  final CsvWorkspace csv;
  final PhotoWorkspace photos;
  void clear([String? shop]) {
    csv.clear(shop);
    photos.clear(shop);
  }
}
