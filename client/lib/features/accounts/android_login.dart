import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../purchases/assignment.dart';
import '../purchases/deliveries.dart';
import '../purchases/suppliers.dart';
import '../sales/credit_customers.dart';
import '../shell/directory.dart';
import 'android_auth_api.dart';
import 'android_session.dart';
import 'android_vault.dart';
import 'phone_form.dart';
import 'pin_gate.dart';

/// Only mounted on Android with an explicit build-time service origin.
class AndroidLogin extends StatefulWidget {
  const AndroidLogin({
    super.key,
    required this.origin,
    required this.home,
    this.clientFactory,
  });
  final String origin;
  final Widget Function(
    ShopLoader,
    ProductLoader,
    ProductWriter,
    CatalogWorkspace,
  )
  home;
  final http.Client Function()? clientFactory;

  @override
  State<AndroidLogin> createState() => _AndroidLoginState();
}

class _AndroidLoginState extends State<AndroidLogin>
    with WidgetsBindingObserver {
  AndroidSession? _session;
  CatalogWorkspace? _workspace;
  late Future<bool?> _stored;
  bool _enroll = false;
  bool _leaving = false;
  bool _eraseFailed = false;
  bool _localOnly = false;
  bool _active = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _active =
        WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed;
    _start();
  }

  Future<bool?> _probe(AndroidSession session) async {
    try {
      return await session.lockAndCheck();
    } on VaultFailure {
      return null;
    }
  }

  void _start() {
    final client = widget.clientFactory?.call() ?? http.Client();
    try {
      late final AndroidSession session;
      session = AndroidSession(
        AndroidAuthApi(Uri.parse(widget.origin), client),
        onEnrollmentCleanupFailed: () {
          if (!mounted || session != _session) return;
          setState(() {
            _enroll = false;
            _eraseFailed = true;
            _start();
          });
        },
      );
      _session = session;
      _workspace?.clear();
      _workspace = CatalogWorkspace(
        session.imports,
        session.photo,
        session.writePhoto,
        stock: session.stock,
        adjust: session.adjust,
        order: session.order,
        history: session.history,
        openings: session.openings,
        postOpening: session.postOpening,
        postAmount: session.postAmount,
        postItems: session.postItems,
        previewReturn: session.previewReturn,
        postReturn: session.postReturn,
        receipt: session.receipt,
        assignments: AssignmentDirectory(session.recipients, session.assign),
        deliveries: DeliveryInbox(session.deliveries, session.receive),
        customers: CreditDirectory(session.customers, session.createCustomer),
        suppliers: SupplierDirectory(session.suppliers, session.createSupplier),
      );
      if (!_eraseFailed) _stored = _probe(session);
    } on FormatException {
      client.close();
    } on ArgumentError {
      client.close();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    setState(() {
      _active = state == AppLifecycleState.resumed;
      final session = _session;
      if (!_active && session != null && !_leaving && !_eraseFailed) {
        if (_enroll) {
          _enroll = false;
          _stored = _probe(session);
        } else {
          session.lock();
        }
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _workspace?.clear();
    _session?.dispose();
    super.dispose();
  }

  Future<void> _signOut() async {
    if (_leaving) return;
    _workspace?.clear();
    setState(() => _leaving = true);
    try {
      _localOnly = !await _session!.logout();
      _session = null;
    } on VaultFailure {
      _eraseFailed = true;
      // A failed logout is terminal. Retry cleanup with a fresh client.
      _session = null;
    }
    if (!mounted) return;
    setState(() {
      _leaving = false;
      _enroll = false;
      _start();
    });
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final session = _session;
    if (session == null)
      return Scaffold(body: Center(child: Text(l.loginUnavailable)));
    const waiting = Scaffold(body: Center(child: CircularProgressIndicator()));
    if (_leaving) return waiting;
    if (_eraseFailed) {
      return Scaffold(
        body: SafeArea(
          child: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(l.eraseFailed),
                TextButton(
                  onPressed: () {
                    _eraseFailed = false;
                    _signOut();
                  },
                  child: Text(l.retryLogin),
                ),
              ],
            ),
          ),
        ),
      );
    }
    return FutureBuilder<bool?>(
      future: _stored,
      builder: (context, status) {
        if (status.connectionState != ConnectionState.done) return waiting;
        if (status.hasError || status.data == null)
          return Scaffold(body: Center(child: Text(l.loginUnavailable)));
        if (status.data == true || _enroll) {
          return PinGate(
            lock: session,
            enroll: _enroll,
            onSignOut: _signOut,
            child: Column(
              children: [
                Expanded(
                  child: widget.home(
                    session.shops,
                    session.products,
                    session.writeProduct,
                    _workspace!,
                  ),
                ),
                SafeArea(
                  top: false,
                  child: TextButton(
                    onPressed: _signOut,
                    child: Text(l.signOut),
                  ),
                ),
              ],
            ),
          );
        }
        return PhoneForm(
          session: session,
          active: _active,
          localOnly: _localOnly,
          onVerified: () {
            if (_active && mounted) setState(() => _enroll = true);
          },
        );
      },
    );
  }
}
