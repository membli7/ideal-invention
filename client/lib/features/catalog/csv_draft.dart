import 'package:flutter/foundation.dart';

import '../accounts/login_challenge.dart';
import 'catalog_imports.dart';
import 'csv_picker.dart';
import 'product_import.dart';

enum CsvProblem { invalid, oversized, throttled, conflict, preview, uncertain }

/// Volatile, scoped to one signed-in session and one selected shop.
/// Returning from the system picker never starts a network request.
final class CsvDraft extends ChangeNotifier {
  CsvDraft(
    this.shopId,
    this._imports, {
    Future<List<int>?> Function() pick = chooseCsv,
  }) : _pick = pick;
  final String shopId;
  final CatalogImports _imports;
  final Future<List<int>?> Function() _pick;
  bool _disposed = false;
  bool _busy = false;
  bool _saved = false;
  bool _attempted = false;
  List<int>? _file;
  ReviewedCsv? _review;
  AuthFailure? _denied;
  CsvProblem? _problem;
  bool get busy => _busy;
  bool get saved => _saved;
  bool get attempted => _attempted;
  bool get selected => _file != null;
  ProductPreview? get preview => _review?.preview;
  CsvProblem? get problem => _problem;
  AuthFailure? get denied => _denied;

  bool get _blocked => _disposed || _busy || _saved || _denied != null;

  Future<void> select() async {
    if (_blocked || _attempted) return;
    _busy = true;
    _problem = null;
    notifyListeners();
    try {
      final bytes = await _pick();
      if (!_disposed && bytes != null) {
        _file = bytes;
        _review = null;
      }
    } on CsvPickFailure catch (failure) {
      _file = null;
      _review = null;
      _problem = failure.oversized ? CsvProblem.oversized : CsvProblem.invalid;
    } finally {
      _finish();
    }
  }

  Future<void> submit() async {
    if (_blocked || _problem == CsvProblem.conflict) return;
    final review = _review;
    if (review == null && _file == null ||
        review != null && !review.preview.canConfirm)
      return;
    _busy = true;
    _problem = null;
    notifyListeners();
    try {
      if (review == null) {
        final value = await _imports.preview(shopId, _file!);
        if (!_disposed) {
          _review = value;
          _file = null;
        }
      } else {
        _attempted = true;
        await review.confirm();
        _saved = true;
        _review = null;
      }
    } on AuthFailure catch (failure) {
      if (const {401, 403, 404}.contains(failure.status)) {
        _denied = failure;
        _file = null;
        _review = null;
      } else {
        _problem = switch (failure.status) {
          409 => CsvProblem.conflict,
          429 => CsvProblem.throttled,
          413 => CsvProblem.oversized,
          400 || 415 => CsvProblem.invalid,
          _ => _attempted ? CsvProblem.uncertain : CsvProblem.preview,
        };
        if (_problem == CsvProblem.invalid ||
            _problem == CsvProblem.oversized) {
          _file = null;
          _review = null;
          _attempted = false;
        }
      }
    } finally {
      _finish();
    }
  }

  void _finish() {
    _busy = false;
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _file = null;
    _review = null;
    super.dispose();
  }
}
