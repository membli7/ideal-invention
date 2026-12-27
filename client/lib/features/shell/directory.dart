import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import 'shop_page.dart';

typedef ShopLoader = Future<ShopPage> Function(String? cursor);

/// Keep this inside the authenticated branch. Removing it also drops the page.
class ShopDirectory extends StatefulWidget {
  const ShopDirectory({super.key, required this.load, required this.onBack});

  final ShopLoader load;
  final VoidCallback onBack;

  @override
  State<ShopDirectory> createState() => _ShopDirectoryState();
}

class _ShopDirectoryState extends State<ShopDirectory> {
  String? _cursor;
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
                  for (final name in page.names)
                    Card(
                      child: ListTile(
                        leading: const Icon(Icons.storefront),
                        title: Text(name),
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
