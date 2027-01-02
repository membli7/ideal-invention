import 'dart:async';
import 'dart:typed_data';

import '../catalog/catalog_imports.dart';
import '../catalog/photo_write.dart';
import '../catalog/product_page.dart';
import '../catalog/product_photo.dart';
import '../catalog/product_query.dart';
import '../catalog/product_write.dart';
import '../ledger/openings.dart';
import '../purchases/adjustment.dart';
import '../purchases/assignment.dart';
import '../purchases/deliveries.dart';
import '../purchases/order.dart';
import '../purchases/stock_page.dart';
import '../purchases/suppliers.dart';
import '../sales/credit_customers.dart';
import '../sales/amount_sale.dart';
import '../sales/item_return.dart';
import '../sales/item_sale.dart';
import '../sales/credit_preview.dart';
import '../sales/receipt.dart';
import '../shell/shop_page.dart';
import 'android_auth_api.dart';
import 'android_vault.dart';
import 'pin_lock.dart';

/// One session owner per Android foreground isolate. A local PIN never
/// creates a server session and a verified OTP alone never opens the app.
final class AndroidSession implements LocalLock, PhoneLogin {
  AndroidSession(this._api, {this.onEnrollmentCleanupFailed});

  final void Function()? onEnrollmentCleanupFailed;

  final AndroidAuthApi _api;
  final _pin = PinLock();
  static const _vault = AndroidVault();
  AndroidTokens? _pending;
  Completer<void>? _working;
  Future<bool>? _logout;
  bool _ready = false;
  bool _ended = false;
  int _generation = 0;

  @override
  bool get isOpen => _ready && !_ended && _pin.isOpen;

  @override
  void lock() {
    _generation++;
    _ready = false;
    _pending = null;
    _pin.lock();
  }

  // Recheck storage only after an interrupted enrollment has settled.
  Future<bool> lockAndCheck() async {
    lock();
    await _working?.future;
    if (_ended) throw const VaultFailure();
    return _vault.hasSession();
  }

  Future<T> _exclusive<T>(Future<T> Function() perform) async {
    if (_working != null || _ended) throw const AuthFailure();
    final done = _working = Completer<void>();
    try {
      return await perform();
    } finally {
      _working = null;
      done.complete();
    }
  }

  Future<void> request(LoginChallenge challenge) => _exclusive(() async {
    if (_pending != null || await _vault.hasSession())
      throw const AuthFailure();
    await _api.request(challenge);
  });

  Future<void> verify(LoginChallenge challenge, String code) => _exclusive(
    () async {
      final generation = _generation;
      if (_pending != null || await _vault.hasSession())
        throw const AuthFailure();
      final verified = await _api.verify(challenge, code);
      if (generation != _generation) throw const AuthFailure();
      // A crash between saving the PIN and the pair may leave only a verifier.
      // Replace it only after fresh proof and another absence check.
      if (await _vault.hasSession()) throw const AuthFailure();
      if (await _vault.readPinRecord() != null) await _vault.clearPinRecord();
      if (generation != _generation) throw const AuthFailure();
      _pending = verified;
    },
  );

  @override
  Future<PinResult> enroll(String pin) async {
    final grant = _pending;
    if (grant == null || _ended) return PinResult.unavailable;
    if (_working != null) return PinResult.busy;
    return _exclusive(() async {
      final result = await _pin.enroll(pin);
      if (result != PinResult.open) return result;
      _pending = null;
      try {
        await _vault.save(grant);
      } on VaultFailure {
        try {
          await _invalidate();
        } on VaultFailure {
          // The write may have reached storage. Only allow a cleanup retry,
          // even if the PIN screen was unmounted while saving.
          final notify = onEnrollmentCleanupFailed;
          if (notify == null) rethrow;
          notify();
        }
        return PinResult.unavailable;
      }
      _ready = true;
      return isOpen ? PinResult.open : PinResult.cancelled;
    });
  }

  @override
  Future<PinResult> unlock(String pin) async {
    if (_ended || _pending != null) return PinResult.unavailable;
    if (_working != null) return PinResult.busy;
    return _exclusive(() async {
      _ready = false;
      final result = await _pin.unlock(pin);
      if (result != PinResult.open) return result;
      try {
        if (await _vault.read() == null) throw const VaultFailure();
      } on VaultFailure {
        lock();
        return PinResult.unavailable;
      }
      _ready = true;
      return isOpen ? PinResult.open : PinResult.cancelled;
    });
  }

  Future<ShopPage> shops(String? cursor) =>
      _withSession((tokens, _) => _api.shops(tokens, cursor));

  Future<void> writePhoto(PhotoWrite write) => _withSession(
    (tokens, active) => _api.writePhoto(tokens, write, active: active),
  );

  Future<Uint8List> photo(ProductPhoto query) => _withSession(
    (tokens, active) => _api.photo(tokens, query, active: active),
  );

  Future<RecipientPage> recipients(RecipientQuery query) =>
      _withSession((tokens, _) => _api.recipients(tokens, query));

  Future<CreditPreview> previewReturn(PreviewQuery query) =>
      _withSession((tokens, _) => _api.previewReturn(tokens, query));

  Future<SaleReceipt> receipt(ReceiptQuery query) =>
      _withSession((tokens, _) => _api.receipt(tokens, query));

  Future<Openings> openings(OpeningQuery query) =>
      _withSession((tokens, _) => _api.openings(tokens, query));

  Future<HistoryPage> history(HistoryQuery query) =>
      _withSession((tokens, _) => _api.history(tokens, query));

  Future<DeliveryPage> deliveries(DeliveryQuery query) =>
      _withSession((tokens, _) => _api.deliveries(tokens, query));

  Future<CustomerPage> customers(CustomerQuery query) =>
      _withSession((tokens, _) => _api.customers(tokens, query));

  Future<SupplierPage> suppliers(SupplierQuery query) =>
      _withSession((tokens, _) => _api.suppliers(tokens, query));

  Future<StockPage> stock(StockQuery query) =>
      _withSession((tokens, _) => _api.stock(tokens, query));

  Future<ProductPage> products(ProductQuery query) =>
      _withSession((tokens, _) => _api.products(tokens, query));

  CatalogImports get imports => CatalogImports(
    (upload) => _withSession(
      (tokens, active) => _api.upload(tokens, upload, active: active),
    ),
  );

  Future<void> order(OrderRequest write) => _withSession(
    (tokens, active) => _api.order(tokens, write, active: active),
  );

  Future<void> assign(Assignment write) => _withSession(
    (tokens, active) => _api.assign(tokens, write, active: active),
  );

  Future<void> receive(DeliveryReceipt write) => _withSession(
    (tokens, active) => _api.receive(tokens, write, active: active),
  );

  Future<void> createCustomer(CustomerWrite write) => _withSession(
    (tokens, active) => _api.createCustomer(tokens, write, active: active),
  );

  Future<void> createSupplier(SupplierWrite write) => _withSession(
    (tokens, active) => _api.createSupplier(tokens, write, active: active),
  );

  Future<void> postOpening(OpeningWrite write) => _withSession(
    (tokens, active) => _api.postOpening(tokens, write, active: active),
  );

  Future<void> postAmount(AmountSale write) => _withSession(
    (tokens, active) => _api.postAmount(tokens, write, active: active),
  );

  Future<void> postItems(ItemSale write) => _withSession(
    (tokens, active) => _api.postItems(tokens, write, active: active),
  );

  Future<void> postReturn(ItemReturn write) => _withSession(
    (tokens, active) => _api.postReturn(tokens, write, active: active),
  );

  Future<void> adjust(Adjustment write) => _withSession(
    (tokens, active) => _api.adjust(tokens, write, active: active),
  );

  Future<void> writeProduct(ProductWrite write) => _withSession(
    (tokens, active) => _api.writeProduct(tokens, write, active: active),
  );

  Future<T> _withSession<T>(
    Future<T> Function(AndroidTokens, bool Function()) load,
  ) => _exclusive(() async {
    if (!isOpen) throw const AuthFailure();
    final generation = _generation;
    bool active() => isOpen && generation == _generation;
    final current = await _vault.read();
    if (current == null || !active()) {
      throw const AuthFailure();
    }
    final result = await load(current, active);
    if (!active()) throw const AuthFailure();
    return result;
  });

  Future<void> refresh() => _exclusive(() async {
    if (!isOpen) throw const AuthFailure();
    try {
      final current = await _vault.read();
      if (current == null) throw const AuthFailure();
      // Retire locally before sending. A restart mid-request must never
      // automatically resubmit a possibly consumed refresh credential.
      await _vault.clear();
      final rotated = await _api.rotate(current);
      await _vault.save(rotated);
    } on Exception {
      await _invalidate();
      throw const AuthFailure();
    }
  });

  Future<void> _invalidate() async {
    dispose();
    await _pin.endSession();
  }

  Future<bool> logout() => _logout ??= _end();

  Future<bool> _end() async {
    lock();
    _ended = true;
    await _working?.future;
    try {
      final latest = await _vault.read();
      if (latest == null) return false;
      await _api.logout(latest);
      return true;
    } on AuthFailure {
      return false;
    } finally {
      await _invalidate();
    }
  }

  void dispose() {
    lock();
    _ended = true;
    _api.close();
  }
}
