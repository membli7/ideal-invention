import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'credit_customers.dart';

class CustomerPicker extends StatefulWidget {
  const CustomerPicker({
    super.key,
    required this.shop,
    required this.directory,
    required this.onPick,
    required this.onDenied,
    required this.onBack,
  });
  final String shop;
  final CreditDirectory directory;
  final void Function(String id, String label) onPick;
  final ValueChanged<AuthFailure> onDenied;
  final VoidCallback onBack;

  @override
  State<CustomerPicker> createState() => _CustomerPickerState();
}

class _CustomerPickerState extends State<CustomerPicker> {
  final _label = TextEditingController();
  CustomerPage? _page;
  String? _cursor;
  bool _adding = false;
  bool _busy = false;
  CustomerWrite? _pending;
  Exception? _error;

  @override
  void initState() {
    super.initState();
    _load(null);
  }

  @override
  void dispose() {
    _label.dispose();
    super.dispose();
  }

  void _fail(Exception error) {
    if (!mounted) return;
    if (error is AuthFailure && const {401, 403, 404}.contains(error.status)) {
      widget.onDenied(error);
      return;
    }
    setState(() {
      _busy = false;
      _error = error;
    });
  }

  Future<void> _load(String? cursor) async {
    if (_busy) return;
    setState(() {
      _page = null;
      _error = null;
      _adding = false;
      _cursor = cursor;
      _busy = true;
    });
    try {
      final page = await widget.directory.load(
        CustomerQuery(widget.shop, cursor: cursor),
      );
      if (!mounted) return;
      if (page.items.any((c) => c.shopId != widget.shop))
        throw const AuthFailure();
      setState(() {
        _page = page;
        _busy = false;
      });
    } on Exception catch (e) {
      _fail(e);
    }
  }

  Future<void> _save() async {
    if (_busy || !_adding) return;
    FocusScope.of(context).unfocus();
    final retry = _pending != null;
    try {
      final write = _pending ??= CustomerWrite(widget.shop, _label.text.trim());
      setState(() {
        _busy = true;
        _error = null;
      });
      await widget.directory.create(write);
      if (mounted) widget.onPick(write.id, write.data['label']!);
    } on Exception catch (e) {
      if (!retry &&
          e is AuthFailure &&
          const {400, 413, 415}.contains(e.status))
        _pending = null;
      _fail(e);
    }
  }

  void _back() {
    if (!_adding) return widget.onBack();
    _pending = null;
    _label.clear();
    _load(null);
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final page = _page;
    final conflict = switch (_error) {
      AuthFailure(status: 409) => true,
      _ => false,
    };
    return Scaffold(
      appBar: AppBar(
        title: Text(l.pickCustomer, overflow: TextOverflow.ellipsis),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: _busy || (_pending != null && !conflict) ? null : _back,
        ),
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (_busy)
              const LinearProgressIndicator()
            else if (_adding) ...[
              if (_pending == null)
                TextField(
                  controller: _label,
                  enableSuggestions: false,
                  autocorrect: false,
                  decoration: InputDecoration(labelText: l.customerLabel),
                ),
              if (_error != null)
                Text(
                  conflict
                      ? l.supplierConflict
                      : _pending == null
                      ? l.customerNameError
                      : l.orderUnknown,
                ),
              if (!conflict)
                FilledButton(
                  onPressed: _save,
                  child: Text(_pending == null ? l.saveProduct : l.retryLogin),
                ),
            ] else if (page == null) ...[
              Text(_error is ShopOffline ? l.shopOffline : l.customerLoadError),
              TextButton(
                onPressed: () => _load(_cursor),
                child: Text(l.retryLogin),
              ),
              if (_cursor != null)
                TextButton(
                  onPressed: () => _load(null),
                  child: Text(l.firstShops),
                ),
            ] else ...[
              if (page.items.isEmpty) Text(l.customerEmpty),
              OutlinedButton(
                onPressed: () => setState(() {
                  _adding = true;
                  _page = null;
                }),
                child: Text(l.addCustomer),
              ),
              for (final customer in page.items)
                ListTile(
                  title: Text(customer.label),
                  subtitle: Text(customer.id),
                  onTap: () => widget.onPick(customer.id, customer.label),
                ),
              if (page.next != null)
                FilledButton(
                  onPressed: () => _load(page.next),
                  child: Text(l.nextShops),
                ),
              if (_cursor != null)
                TextButton(
                  onPressed: () => _load(null),
                  child: Text(l.firstShops),
                ),
            ],
          ],
        ),
      ),
    );
  }
}
