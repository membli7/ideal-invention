import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../catalog/catalog_imports.dart';
import '../catalog/photo_write.dart';
import '../catalog/product_page.dart';
import '../catalog/product_photo.dart';
import '../catalog/product_query.dart';
import '../catalog/product_write.dart';
import '../ledger/openings.dart';
import '../purchases/adjustment.dart';
import '../purchases/assignment.dart';
import '../purchases/confirmation.dart';
import '../purchases/deliveries.dart';
import '../purchases/order.dart';
import '../purchases/stock_page.dart';
import '../purchases/suppliers.dart';
import '../sales/amount_sale.dart';
import '../sales/credit_customers.dart';
import '../sales/item_return.dart';
import '../sales/item_sale.dart';
import '../sales/credit_preview.dart';
import '../sales/receipt.dart';
import '../shell/shop_page.dart';
import 'browser_cookie_stub.dart'
    if (dart.library.js_interop) 'browser_cookie_web.dart';
import 'login_challenge.dart';
import 'session_device.dart';

export 'login_challenge.dart';
export 'session_device.dart';

/// Browser fetch owns the session cookie. The app only supplies Django's
/// CSRF header, using a fresh read after bootstrap on every write.
final class BrowserAuthApi implements PhoneLogin {
  factory BrowserAuthApi.current() {
    if (!kIsWeb || Uri.base.scheme != 'https') throw const AuthFailure();
    return BrowserAuthApi(
      Uri.parse(Uri.base.origin),
      http.Client(),
      () => browserCookies,
    );
  }

  @visibleForTesting
  BrowserAuthApi(this._origin, this._client, this._cookies) {
    if (_origin.scheme != 'https' ||
        _origin.host.isEmpty ||
        _origin.userInfo.isNotEmpty ||
        _origin.hasQuery ||
        _origin.hasFragment ||
        !{'', '/'}.contains(_origin.path)) {
      throw ArgumentError();
    }
  }

  final Uri _origin;
  final http.Client _client;
  final String Function() _cookies;
  bool _closed = false;
  bool _busy = false;

  void close() {
    if (_closed) return;
    _closed = true;
    _client.close();
  }

  CatalogImports get imports => CatalogImports(
    (upload) => _exclusive(() async {
      await _send('/auth/csrf', 204);
      return _send(
        upload.path,
        upload.status,
        upload: upload,
        jsonLimit: upload.limit,
      );
    }),
  );

  Future<void> postOpening(OpeningWrite write) =>
      _create(write.path, write.data, write.id);

  Future<void> postAmount(AmountSale write) =>
      _create(write.path, write.data, write.id);

  Future<void> postItems(ItemSale write) =>
      _create(write.path, write.data, write.id);

  Future<void> postReturn(ItemReturn write) =>
      _create(write.path, write.data, write.id);

  Future<void> adjust(Adjustment write) =>
      _create(write.path, write.data, write.id);

  Future<void> order(OrderRequest write) =>
      _create(write.path, write.data, write.id);

  Future<void> assign(Assignment write) =>
      _create(write.path, write.data, write.id);

  Future<void> receive(DeliveryReceipt write) =>
      _create(write.path, write.data, write.id);

  Future<void> createCustomer(CustomerWrite write) =>
      _create(write.path, write.data, write.id);

  Future<void> createSupplier(SupplierWrite write) =>
      _create(write.path, write.data, write.id);

  Future<void> _create(String path, Map<String, Object> data, String id) =>
      _exclusive(() async {
        await _send('/auth/csrf', 204);
        final bytes = await _send(path, 201, data: data, jsonLimit: 1024);
        confirmCreation(id, bytes);
      });

  Future<void> writeProduct(ProductWrite write) => _exclusive(() async {
    await _send('/auth/csrf', 204);
    final bytes = await _send(
      write.path,
      write.status,
      data: write.data,
      jsonLimit: 1024,
    );
    write.confirm(bytes);
  });

  Future<void> writePhoto(PhotoWrite write) => _exclusive(() async {
    await _send('/auth/csrf', 204);
    final reply = await _send(write.path, 201, photo: write, jsonLimit: 1024);
    write.confirm(reply);
  });

  Future<Uint8List> photo(ProductPhoto query) =>
      _exclusive(() => query.read(_client, _origin, active: () => !_closed));

  Future<RecipientPage> recipients(RecipientQuery query) =>
      _exclusive(() async {
        final page = await query.read(_client, _origin);
        if (_closed) throw const AuthFailure();
        return page;
      });

  Future<CreditPreview> previewReturn(PreviewQuery query) =>
      _exclusive(() async {
        final page = await query.read(_client, _origin);
        if (_closed) throw const AuthFailure();
        return page;
      });

  Future<SaleReceipt> receipt(ReceiptQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<Openings> openings(OpeningQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<HistoryPage> history(HistoryQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<DeliveryPage> deliveries(DeliveryQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<CustomerPage> customers(CustomerQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<SupplierPage> suppliers(SupplierQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<StockPage> stock(StockQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<ProductPage> products(ProductQuery query) => _exclusive(() async {
    final page = await query.read(_client, _origin);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<ShopPage> shops(String? cursor) => _exclusive(() async {
    final page = await ShopPage.read(_client, _origin, cursor);
    if (_closed) throw const AuthFailure();
    return page;
  });

  Future<void> request(LoginChallenge challenge) =>
      _post('/auth/otp/request', challenge.requestBody, 202);

  Future<void> verify(LoginChallenge challenge, String code) async {
    await _post('/auth/otp/verify', challenge.verificationBody(code), 204);
  }

  Future<void> logout() => _post('/auth/logout', {}, 204);

  /// An empty result is reserved for an explicit signed-out response.
  Future<List<SessionDevice>> devices() => _exclusive(() async {
    try {
      final bytes = await _send('/auth/devices', 200, jsonLimit: 65536);
      return SessionDevice.decode(bytes);
    } on AuthFailure catch (e) {
      if (e.status == 401) return const <SessionDevice>[];
      rethrow;
    }
  });

  Future<void> revoke(SessionDevice device) =>
      _post('/auth/devices/${device.id}/revoke', {}, 204);

  String _csrf() {
    const prefix = 'csrftoken=';
    final String jar;
    try {
      jar = _cookies();
    } catch (_) {
      // The browser may throw a script error when storage is blocked.
      throw const AuthFailure();
    }
    final values = jar
        .split(';')
        .map((item) => item.trim())
        .where((item) => item.startsWith(prefix));
    if (values.length != 1) throw const AuthFailure();
    final token = values.single.substring(prefix.length);
    if (!RegExp(r'^[A-Za-z0-9]{32}$').hasMatch(token))
      throw const AuthFailure();
    return token;
  }

  Future<void> _post(String path, Map<String, String> data, int status) =>
      _exclusive(() async {
        await _send('/auth/csrf', 204);
        await _send(path, status, data: data);
      });

  Future<T> _exclusive<T>(Future<T> Function() operation) async {
    if (_closed || _busy) throw const AuthFailure();
    _busy = true;
    try {
      return await operation();
    } on ShopOffline {
      rethrow;
    } on AuthFailure {
      rethrow;
    } on Exception {
      throw const AuthFailure();
    } finally {
      _busy = false;
    }
  }

  Future<List<int>> _send(
    String path,
    int status, {
    Map<String, Object>? data,
    CatalogUpload? upload,
    PhotoWrite? photo,
    int jsonLimit = 0,
  }) async {
    if (_closed) throw const AuthFailure();
    final abort = Completer<void>();
    final req = http.AbortableRequest(
      data == null && upload == null && photo == null ? 'GET' : 'POST',
      _origin.resolve(path),
      abortTrigger: abort.future,
    )..followRedirects = false;
    if (data != null || upload != null || photo != null) {
      req.headers['x-csrftoken'] = _csrf();
      req.headers['content-type'] = upload?.media ?? 'application/json';
      if (photo != null) req.headers.addAll(photo.headers);
      req.bodyBytes =
          photo?.bytes ?? upload?.bytes ?? utf8.encode(jsonEncode(data));
    }
    Future<List<int>> receive() async {
      final result = await _client.send(req);
      if (result.statusCode != status) throw AuthFailure(result.statusCode);
      if (jsonLimit > 0 &&
          result.headers['content-type']?.split(';').first.trim() !=
              'application/json')
        throw const AuthFailure();
      final bytes = <int>[];
      await for (final chunk in result.stream) {
        if (bytes.length + chunk.length > jsonLimit) throw const AuthFailure();
        bytes.addAll(chunk);
      }
      if (_closed) throw const AuthFailure();
      return bytes;
    }

    try {
      return await receive().timeout(const Duration(seconds: 15));
    } finally {
      abort.complete();
    }
  }
}
