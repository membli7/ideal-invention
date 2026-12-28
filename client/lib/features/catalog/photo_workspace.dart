import 'dart:typed_data';

import 'package:flutter/foundation.dart' show ChangeNotifier;

import '../accounts/login_challenge.dart';
import 'photo_picker.dart';
import 'photo_write.dart';
import 'product_page.dart';
import 'product_photo.dart';

enum PhotoError { invalid, tooLarge, conflict, throttled, uncertain }

/// A session may hold one selection across a picker-induced PIN lock.
/// Dropping this object or clearing it invalidates any pending result.
final class PhotoWorkspace extends ChangeNotifier {
  PhotoWorkspace({
    required this.read,
    required Future<void> Function(PhotoWrite) write,
    Future<Uint8List?> Function() pick = choosePhoto,
  }) : _write = write,
       _pick = pick;
  final Future<Uint8List> Function(ProductPhoto) read;
  final Future<void> Function(PhotoWrite) _write;
  final Future<Uint8List?> Function() _pick;
  int _generation = 0;
  String? _shop;
  ProductSummary? _product;
  PhotoWrite? _request;
  bool _busy = false, _attempted = false, _saved = false;
  AuthFailure? _denied;
  PhotoError? _error;

  bool get pending => _shop != null;
  ProductSummary? forShop(String shop) => _shop == shop ? _product : null;
  bool get busy => _busy;
  bool get attempted => _attempted;
  bool get saved => _saved;
  AuthFailure? get denied => _denied;
  PhotoError? get error => _error;
  Uint8List? get selection => _request?.bytes;

  void clear([String? shop]) {
    if (shop != null && shop != _shop) return;
    _generation++;
    _shop = null;
    _product = null;
    _request = null;
    _error = null;
    _denied = null;
    _busy = _attempted = _saved = false;
  }

  Future<void> choose(String shop, ProductSummary product) async {
    final version = product.version;
    if (_busy ||
        _attempted ||
        version == null ||
        (pending && forShop(shop)?.id != product.id))
      return;
    final generation = ++_generation;
    _shop = shop;
    _product = product;
    _busy = true;
    _error = null;
    notifyListeners();
    try {
      final bytes = await _pick();
      if (_generation != generation) return;
      if (bytes != null)
        _request = PhotoWrite(shop, product.id, version, bytes);
    } on PhotoPickFailure catch (e) {
      if (_generation == generation)
        _error = e.oversized ? PhotoError.tooLarge : PhotoError.invalid;
    } on FormatException {
      if (_generation == generation) _error = PhotoError.invalid;
    } finally {
      if (_generation == generation) {
        _busy = false;
        if (_error != null) _request = null;
        if (_request == null && _error == null) clear();
        notifyListeners();
      }
    }
  }

  Future<void> save(String shop, ProductSummary product) async {
    final write = _request;
    if (write == null ||
        _busy ||
        _saved ||
        _denied != null ||
        _error == PhotoError.conflict ||
        forShop(shop)?.id != product.id)
      return;
    _busy = _attempted = true;
    _error = null;
    final generation = _generation;
    notifyListeners();
    try {
      await _write(write);
      if (generation == _generation) _saved = true;
    } on AuthFailure catch (e) {
      if (generation != _generation) return;
      if (const {401, 403, 404}.contains(e.status)) {
        _denied = e;
        _request = null;
      } else if (const {400, 413, 415}.contains(e.status)) {
        _error = e.status == 413 ? PhotoError.tooLarge : PhotoError.invalid;
        _request = null;
        _attempted = false;
      } else {
        _error = switch (e.status) {
          409 => PhotoError.conflict,
          429 => PhotoError.throttled,
          _ => PhotoError.uncertain,
        };
      }
    } finally {
      if (generation == _generation) {
        _busy = false;
        notifyListeners();
      }
    }
  }
}
