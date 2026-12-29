import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../catalog/catalog_workspace.dart';
import '../catalog/product_browser.dart';
import 'shop_page.dart';

import '../catalog/product_editor.dart';
export '../catalog/catalog_workspace.dart' show CatalogWorkspace;
export '../catalog/product_browser.dart' show ProductLoader;
export '../catalog/product_editor.dart' show ProductWriter;

typedef ShopLoader = Future<ShopPage> Function(String? cursor);

/// Keep this inside the authenticated branch. Removing it also drops the page.
class ShopDirectory extends StatefulWidget {
  const ShopDirectory({
    super.key,
    required this.load,
    required this.products,
    required this.write,
    required this.workspace,
    required this.onBack,
  });

  final ShopLoader load;
  final ProductLoader products;
  final ProductWriter write;
  final CatalogWorkspace workspace;
  final VoidCallback onBack;

  @override
  State<ShopDirectory> createState() => _ShopDirectoryState();
}

class _ShopDirectoryState extends State<ShopDirectory> {
  String? _cursor;
  int? _selected;
  ShopPage? _page;
  Exception? _error;
  bool _reading = false;

  @override
  void initState() {
    super.initState();
    _open(null);
  }

  Future<void> _open(String? cursor) async {
    if (_reading) return;
    _reading = true;
    setState(() {
      _cursor = cursor;
      _page = null;
      _error = null;
    });
    try {
      final page = await widget.load(cursor);
      if (mounted) setState(() => _page = page);
    } on Exception catch (error) {
      if (mounted) setState(() => _error = error);
    } finally {
      _reading = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final page = _page;
    final index = _selected;
    if (index != null && page != null) {
      return ProductBrowser(
        key: ValueKey(page.ids[index]),
        shopId: page.ids[index],
        name: page.names[index],
        load: widget.products,
        write: widget.write,
        workspace: widget.workspace,
        onBack: () => setState(() => _selected = null),
        onDenied: (failure) => setState(() {
          _selected = null;
          _page = null;
          _cursor = null;
          _error = failure;
        }),
      );
    }
    final error = _error;
    final waiting = page == null && error == null;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(Icons.arrow_back),
          onPressed: widget.onBack,
        ),
        title: Text(l.myShops),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey(_cursor),
              padding: const EdgeInsets.all(16),
              children: [
                if (waiting) ...[
                  const LinearProgressIndicator(),
                  const SizedBox(height: 16),
                  Text(l.loadingShops),
                ] else if (page == null) ...[
                  Text(switch (error) {
                    ShopOffline() => l.shopOffline,
                    AuthFailure(status: 401) => l.shopSignedOut,
                    _ => l.shopError,
                  }),
                  const SizedBox(height: 16),
                  if (error is! AuthFailure || error.status != 401)
                    FilledButton(
                      onPressed: () => _open(_cursor),
                      child: Text(l.retryLogin),
                    ),
                ] else ...[
                  if (page.names.isEmpty)
                    Text(_cursor == null ? l.noShops : l.endShops),
                  for (final (index, name) in page.names.indexed)
                    Card(
                      child: ListTile(
                        leading: const Icon(Icons.storefront),
                        title: Text(name),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => setState(() => _selected = index),
                      ),
                    ),
                  const SizedBox(height: 16),
                  if (page.next != null)
                    FilledButton(
                      onPressed: () => _open(page.next),
                      child: Text(l.nextShops),
                    ),
                  TextButton.icon(
                    onPressed: () => _open(null),
                    icon: const Icon(Icons.refresh),
                    label: Text(_cursor == null ? l.reloadShops : l.firstShops),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
