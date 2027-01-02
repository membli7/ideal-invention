import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../purchases/assignment.dart';
import '../purchases/deliveries.dart';
import '../purchases/suppliers.dart';
import '../sales/credit_customers.dart';
import '../shell/directory.dart';
import 'browser_auth_api.dart';
import 'device_list.dart';
import 'phone_form.dart';

class BrowserLogin extends StatefulWidget {
  const BrowserLogin({super.key, required this.create});
  final BrowserAuthApi Function() create;

  @override
  State<BrowserLogin> createState() => _BrowserLoginState();
}

class _BrowserLoginState extends State<BrowserLogin>
    with WidgetsBindingObserver {
  BrowserAuthApi? _api;
  String? _currentDevice;
  CatalogWorkspace? _workspace;
  List<SessionDevice>? _devices;
  bool _showShops = false;
  bool _checking = false;
  bool _refreshAgain = false;
  bool _active = false;
  bool _logoutFailed = false;
  bool _revokeFailed = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _active =
        WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed;
    _check();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    setState(() => _active = state == AppLifecycleState.resumed);
    // Keep a signed-out challenge alive when switching to read an SMS.
    if (_active && (_checking || _devices?.isNotEmpty == true)) _check();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _workspace?.clear();
    _api?.close();
    super.dispose();
  }

  Future<void> _check({bool logout = false, SessionDevice? revoke}) async {
    if (_checking) {
      _refreshAgain = true;
      return;
    }
    setState(() {
      _showShops = false;
      _checking = true;
      _devices = null;
      _logoutFailed = false;
      _revokeFailed = false;
    });
    try {
      final api = _api ??= widget.create();
      try {
        if (logout) await api.logout();
        if (revoke != null) await api.revoke(revoke);
      } on AuthFailure {
        // Read back actual state, never automatically retry a write.
      }
      if (!mounted) return;
      List<SessionDevice> devices;
      do {
        _refreshAgain = false;
        devices = await api.devices();
        if (!mounted) return;
      } while (_refreshAgain);
      final current = devices.isEmpty
          ? null
          : devices.singleWhere((d) => d.current).id;
      if (logout || current != _currentDevice) {
        _workspace?.clear();
        _currentDevice = current;
        _workspace = current == null
            ? null
            : CatalogWorkspace(
                api.imports,
                api.photo,
                api.writePhoto,
                stock: api.stock,
                adjust: api.adjust,
                order: api.order,
                history: api.history,
                openings: api.openings,
                postOpening: api.postOpening,
                postAmount: api.postAmount,
                postItems: api.postItems,
                previewReturn: api.previewReturn,
                postReturn: api.postReturn,
                receipt: api.receipt,
                assignments: AssignmentDirectory(api.recipients, api.assign),
                deliveries: DeliveryInbox(api.deliveries, api.receive),
                customers: CreditDirectory(api.customers, api.createCustomer),
                suppliers: SupplierDirectory(api.suppliers, api.createSupplier),
              );
      }
      _devices = devices;
      _logoutFailed = logout && devices.isNotEmpty;
      _revokeFailed = revoke != null && devices.any((d) => d.id == revoke.id);
    } on AuthFailure {
      _workspace?.clear();
      _workspace = null;
      _currentDevice = null;
      _devices = null;
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final devices = _devices;
    if (devices != null && devices.isEmpty) {
      return PhoneForm(
        session: _api!,
        active: _active,
        localOnly: false,
        onVerified: _check,
        onSessionCheck: _check,
      );
    }
    if (!_active) return const Scaffold();
    if (_checking)
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    if (devices == null) {
      return Scaffold(
        body: SafeArea(
          child: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(l.loginUnavailable),
                TextButton(onPressed: _check, child: Text(l.retryLogin)),
              ],
            ),
          ),
        ),
      );
    }
    if (_showShops) {
      return ShopDirectory(
        load: _api!.shops,
        products: _api!.products,
        write: _api!.writeProduct,
        workspace: _workspace!,
        onBack: _check,
      );
    }
    return DeviceList(
      onShops: () => setState(() => _showShops = true),
      devices: devices,
      warning: _logoutFailed
          ? l.logoutUnconfirmed
          : _revokeFailed
          ? l.revokeUnconfirmed
          : null,
      onRefresh: _check,
      onLogout: () => _check(logout: true),
      onRevoke: (device) => _check(revoke: device),
    );
  }
}
