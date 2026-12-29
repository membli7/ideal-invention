import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'suppliers.dart';

class SupplierPanel extends StatefulWidget {
  const SupplierPanel({
    super.key,
    required this.shop,
    required this.owner,
    this.pick,
    required this.directory,
    required this.onBack,
    required this.onDenied,
  });
  final String shop;
  final bool owner;
  final ValueChanged<Supplier>? pick;
  final SupplierDirectory directory;
  final VoidCallback onBack;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<SupplierPanel> createState() => _SupplierPanelState();
}

class _SupplierPanelState extends State<SupplierPanel> {
  final _input = TextEditingController();
  SupplierPage? _page;
  SupplierWrite? _pending;
  String? _term;
  String? _cursor;
  Exception? _error;
  bool _busy = false;
  bool _adding = false;

  @override
  void initState() {
    super.initState();
    _load(null);
  }

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  void _failed(Exception error) {
    if (!mounted) return;
    if (error is AuthFailure && const {401, 403, 404}.contains(error.status)) {
      widget.onDenied(error);
      return;
    }
    setState(() {
      _busy = false;
      _error = error;
      if (error is AuthFailure && error.status == 400) _pending = null;
    });
  }

  Future<void> _load(String? cursor) async {
    if (_busy) return;
    final term = cursor == null ? _input.text.trim() : _term;
    setState(() {
      _term = term == '' ? null : term;
      _cursor = cursor;
      _input.text = _term ?? '';
      _page = null;
      _error = null;
      _busy = true;
    });
    try {
      final result = await widget.directory.load(
        SupplierQuery(widget.shop, term: _term, cursor: cursor),
      );
      if (mounted)
        setState(() {
          _page = result;
          _busy = false;
        });
    } on Exception catch (error) {
      _failed(error);
    }
  }

  void _reset() {
    _adding = false;
    _pending = null;
    _input.clear();
    _load(null);
  }

  bool get _conflict => switch (_error) {
    AuthFailure(status: 409) => true,
    _ => false,
  };
  Future<void> _save() async {
    if (!widget.owner || !_adding || _busy || _conflict) return;
    FocusScope.of(context).unfocus();
    try {
      _pending ??= SupplierWrite(widget.shop, _input.text.trim());
    } on FormatException catch (error) {
      _failed(error);
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.directory.create(_pending!);
      if (!mounted) return;
      _busy = false;
      _reset();
    } on Exception catch (error) {
      _failed(error);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final page = _page;
    final error = _error;
    final conflict = _conflict;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(Icons.arrow_back),
          onPressed: _busy ? null : (_adding ? _reset : widget.onBack),
        ),
        title: Text(_adding ? l.addSupplier : l.suppliersTitle),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey((_adding, _cursor, _term)),
              padding: const EdgeInsets.all(16),
              children: [
                TextField(
                  controller: _input,
                  enabled: !_busy && _pending == null,
                  maxLength: 120,
                  decoration: InputDecoration(labelText: l.supplierName),
                  textInputAction: _adding
                      ? TextInputAction.done
                      : TextInputAction.search,
                  onSubmitted: _adding ? null : (_) => _load(null),
                ),
                if (_busy) const LinearProgressIndicator(),
                if (_adding) ...[
                  if (error != null)
                    Text(
                      conflict
                          ? l.supplierConflict
                          : _pending == null
                          ? l.invalidSupplier
                          : l.productUnconfirmed,
                    ),
                  if (!conflict)
                    FilledButton(
                      onPressed: _busy ? null : _save,
                      child: Text(
                        _pending == null ? l.saveProduct : l.retryLogin,
                      ),
                    ),
                  TextButton(
                    onPressed: _busy ? null : _reset,
                    child: Text(
                      _pending == null ? l.cancelRevoke : l.reloadSuppliers,
                    ),
                  ),
                ] else ...[
                  Wrap(
                    spacing: 8,
                    children: [
                      FilledButton(
                        onPressed: _busy ? null : () => _load(null),
                        child: Text(l.searchProducts),
                      ),
                      if (widget.owner)
                        TextButton(
                          onPressed: _busy
                              ? null
                              : () => setState(() {
                                  _input.clear();
                                  _adding = true;
                                  _error = null;
                                  _page = null;
                                }),
                          child: Text(l.addSupplier),
                        ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  if (_busy)
                    Text(l.loadingSuppliers)
                  else if (page == null) ...[
                    Text(
                      error is ShopOffline ? l.shopOffline : l.supplierError,
                    ),
                    TextButton(
                      onPressed: () => _load(_cursor),
                      child: Text(l.retryLogin),
                    ),
                  ] else ...[
                    if (page.items.isEmpty) Text(l.emptySuppliers),
                    for (final row in page.items)
                      Card(
                        child: ListTile(
                          title: Text(row.name),
                          onTap: widget.pick == null
                              ? null
                              : () => widget.pick!(row),
                        ),
                      ),
                    if (page.next != null)
                      FilledButton(
                        onPressed: () => _load(page.next),
                        child: Text(l.nextShops),
                      ),
                    TextButton(
                      onPressed: _reset,
                      child: Text(
                        _cursor == null ? l.reloadSuppliers : l.firstShops,
                      ),
                    ),
                  ],
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
