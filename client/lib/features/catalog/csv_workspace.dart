import 'dart:async';

import 'catalog_imports.dart';
import 'csv_draft.dart';

/// One file per session, retained across the system picker and PIN gate.
/// Only the matching shop may redisplay it after refreshing permissions.
final class CsvWorkspace {
  CsvWorkspace(this._imports);
  final CatalogImports _imports;
  CsvDraft? _draft;

  bool get pending => _draft != null;
  CsvDraft? forShop(String id) => _draft?.shopId == id ? _draft : null;

  void start(String id) {
    _draft ??= CsvDraft(id, _imports);
  }

  void clear([String? id]) {
    final draft = _draft;
    if (draft == null || id != null && id != draft.shopId) return;
    _draft = null;
    // A completion listener can invoke clear during notifyListeners.
    scheduleMicrotask(draft.dispose);
  }
}
