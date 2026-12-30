import 'dart:typed_data';

import '../purchases/adjustment.dart';
import '../purchases/assignment.dart';
import '../purchases/deliveries.dart';
import '../purchases/order.dart';
import '../purchases/stock_page.dart';
import '../purchases/suppliers.dart';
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
    Future<void> Function(PhotoWrite) write, {
    this.stock,
    this.adjust,
    this.order,
    this.history,
    this.deliveries,
    this.assignments,
    this.suppliers,
  }) : csv = CsvWorkspace(imports),
       photos = PhotoWorkspace(read: read, write: write);
  final Future<StockPage> Function(StockQuery)? stock;
  final Future<void> Function(Adjustment)? adjust;
  final Future<HistoryPage> Function(HistoryQuery)? history;
  final AssignmentDirectory? assignments;
  final DeliveryInbox? deliveries;
  final SupplierDirectory? suppliers;
  final Future<void> Function(OrderRequest)? order;
  final CsvWorkspace csv;
  final PhotoWorkspace photos;
  void clear([String? shop]) {
    csv.clear(shop);
    photos.clear(shop);
  }
}
