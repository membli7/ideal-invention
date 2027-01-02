import 'dart:async';
import 'dart:convert';
import 'dart:io' show Cookie;
import 'dart:typed_data';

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
import 'android_vault.dart';
import 'login_challenge.dart';

export 'login_challenge.dart';

/// One Android transport per session. Discard ambiguous grants and create
/// a new client on fresh login. No automatic retries or redirects.
final class AndroidAuthApi {
  AndroidAuthApi(this._origin, this._client) {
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
  bool _mayRotate = true;
  bool _ended = false;

  void close() {
    _ended = true;
    _client.close();
  }

  Future<List<int>> upload(
    AndroidTokens current,
    CatalogUpload upload, {
    required bool Function() active,
  }) async {
    if (_ended || !active()) throw const AuthFailure();
    final reply = await _post(
      upload.path,
      const {},
      upload.status,
      upload: upload,
      bearer: current.access,
      active: () => !_ended && active(),
    );
    if (_ended ||
        !active() ||
        reply.headers['content-type']?.split(';').first.trim() !=
            'application/json')
      throw const AuthFailure();
    return reply.bodyBytes;
  }

  Future<void> postOpening(
    AndroidTokens current,
    OpeningWrite write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> postAmount(
    AndroidTokens current,
    AmountSale write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> postItems(
    AndroidTokens current,
    ItemSale write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> postReturn(
    AndroidTokens current,
    ItemReturn write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> adjust(
    AndroidTokens current,
    Adjustment write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> order(
    AndroidTokens current,
    OrderRequest write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> assign(
    AndroidTokens current,
    Assignment write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> receive(
    AndroidTokens current,
    DeliveryReceipt write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> createCustomer(
    AndroidTokens current,
    CustomerWrite write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> createSupplier(
    AndroidTokens current,
    SupplierWrite write, {
    required bool Function() active,
  }) => _create(current, write.path, write.data, write.id, active);

  Future<void> _create(
    AndroidTokens current,
    String path,
    Map<String, Object> data,
    String id,
    bool Function() active,
  ) async {
    if (_ended || !active()) throw const AuthFailure();
    final reply = await _post(
      path,
      data,
      201,
      bearer: current.access,
      active: () => !_ended && active(),
    );
    if (_ended ||
        !active() ||
        reply.headers['content-type']?.split(';').first.trim() !=
            'application/json')
      throw const AuthFailure();
    confirmCreation(id, reply.bodyBytes);
  }

  Future<void> writeProduct(
    AndroidTokens current,
    ProductWrite write, {
    required bool Function() active,
  }) async {
    if (_ended || !active()) throw const AuthFailure();
    final reply = await _post(
      write.path,
      write.data,
      write.status,
      bearer: current.access,
      active: () => !_ended && active(),
    );
    if (_ended ||
        !active() ||
        reply.headers['content-type']?.split(';').first.trim() !=
            'application/json')
      throw const AuthFailure();
    try {
      write.confirm(reply.bodyBytes);
    } on FormatException {
      throw const AuthFailure();
    }
  }

  Future<void> writePhoto(
    AndroidTokens current,
    PhotoWrite write, {
    required bool Function() active,
  }) async {
    if (_ended || !active()) throw const AuthFailure();
    final reply = await _post(
      write.path,
      const {},
      201,
      bearer: current.access,
      photo: write,
      active: () => !_ended && active(),
    );
    if (_ended ||
        !active() ||
        reply.headers['content-type']?.split(';').first.trim() !=
            'application/json')
      throw const AuthFailure();
    write.confirm(reply.bodyBytes);
  }

  Future<Uint8List> photo(
    AndroidTokens current,
    ProductPhoto query, {
    required bool Function() active,
  }) => query.read(
    _client,
    _origin,
    access: current.access,
    active: () => !_ended && active(),
  );

  Future<RecipientPage> recipients(
    AndroidTokens current,
    RecipientQuery query,
  ) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<CreditPreview> previewReturn(
    AndroidTokens current,
    PreviewQuery query,
  ) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<SaleReceipt> receipt(AndroidTokens current, ReceiptQuery query) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<Openings> openings(AndroidTokens current, OpeningQuery query) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<HistoryPage> history(AndroidTokens current, HistoryQuery query) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<DeliveryPage> deliveries(
    AndroidTokens current,
    DeliveryQuery query,
  ) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<CustomerPage> customers(
    AndroidTokens current,
    CustomerQuery query,
  ) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<SupplierPage> suppliers(
    AndroidTokens current,
    SupplierQuery query,
  ) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<StockPage> stock(AndroidTokens current, StockQuery query) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<ProductPage> products(
    AndroidTokens current,
    ProductQuery query,
  ) async {
    if (_ended) throw const AuthFailure();
    final page = await query.read(_client, _origin, access: current.access);
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<ShopPage> shops(AndroidTokens current, String? cursor) async {
    if (_ended) throw const AuthFailure();
    final page = await ShopPage.read(
      _client,
      _origin,
      cursor,
      access: current.access,
    );
    if (_ended) throw const AuthFailure();
    return page;
  }

  Future<void> request(LoginChallenge challenge) async {
    await _post('/auth/otp/request', challenge.requestBody, 202);
  }

  Future<AndroidTokens> verify(LoginChallenge challenge, String code) async {
    return _tokens(
      await _post(
        '/auth/android/verify',
        challenge.verificationBody(code),
        200,
      ),
    );
  }

  Future<AndroidTokens> rotate(AndroidTokens current) async {
    if (!_mayRotate || _ended) throw const AuthFailure();
    // A timeout may mean the server already retired the previous grant.
    _mayRotate = false;
    final next = _tokens(
      await _post('/auth/android/refresh', {}, 200, bearer: current.refresh),
    );
    if (_ended ||
        next.refresh == current.refresh ||
        next.access == current.access) {
      throw const AuthFailure();
    }
    _mayRotate = true;
    return next;
  }

  Future<void> logout(AndroidTokens current) async {
    _ended = true;
    await _post('/auth/android/logout', {}, 204, bearer: current.access);
  }

  AndroidTokens _tokens(http.Response response) {
    try {
      if (response.headers['content-type']?.split(';').first.trim() ==
          'application/json') {
        final value = jsonDecode(utf8.decode(response.bodyBytes));
        if (value case {'access': String access, 'refresh': String refresh}
            when value.length == 2) {
          return AndroidTokens(access, refresh);
        }
      }
    } on FormatException {
      throw const AuthFailure();
    }
    throw const AuthFailure();
  }

  Future<http.Response> _post(
    String path,
    Map<String, Object> data,
    int expected, {
    String? bearer,
    CatalogUpload? upload,
    PhotoWrite? photo,
    bool Function()? active,
  }) async {
    try {
      final bootstrap = await _send('GET', '/auth/csrf', 204);
      final cookie = Cookie.fromSetCookieValue(
        bootstrap.headers['set-cookie'] ?? '',
      );
      if (cookie.name != 'csrftoken' ||
          !cookie.secure ||
          cookie.domain != null ||
          cookie.path != '/' ||
          !RegExp(r'^[a-zA-Z0-9]{32}$').hasMatch(cookie.value)) {
        throw const AuthFailure();
      }
      if (active != null && !active()) throw const AuthFailure();
      return await _send(
        'POST',
        path,
        expected,
        headers: {
          'origin': _origin.origin,
          'cookie': 'csrftoken=${cookie.value}',
          'x-csrftoken': cookie.value,
          'content-type': upload?.media ?? 'application/json',
          if (photo != null) ...photo.headers,
          if (bearer != null) 'authorization': 'Bearer $bearer',
        },
        body: photo?.bytes ?? upload?.bytes ?? utf8.encode(jsonEncode(data)),
        limit: upload?.limit ?? 1024,
      );
    } on AuthFailure {
      rethrow;
    } on Exception {
      throw const AuthFailure();
    }
  }

  Future<http.Response> _send(
    String method,
    String path,
    int expected, {
    Map<String, String> headers = const {},
    List<int>? body,
    int limit = 1024,
  }) async {
    final stop = Completer<void>();
    final req =
        http.AbortableRequest(
            method,
            _origin.resolve(path),
            abortTrigger: stop.future,
          )
          ..followRedirects = false
          ..headers.addAll(headers);
    if (body != null) req.bodyBytes = body;
    Future<http.Response> receive() async {
      final response = await _client.send(req);
      final bytes = <int>[];
      await for (final chunk in response.stream) {
        if (bytes.length + chunk.length > limit) throw const AuthFailure();
        bytes.addAll(chunk);
      }
      if (response.statusCode != expected) {
        throw AuthFailure(response.statusCode);
      }
      return http.Response.bytes(bytes, expected, headers: response.headers);
    }

    try {
      return await receive().timeout(const Duration(seconds: 15));
    } finally {
      stop.complete();
    }
  }
}
