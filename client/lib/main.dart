import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'features/accounts/android_login.dart';
import 'features/accounts/android_vault.dart';
import 'features/accounts/browser_auth_api.dart';
import 'features/accounts/browser_login.dart';
import 'features/accounts/pin_gate.dart';
import 'features/accounts/pin_lock.dart';
import 'features/shell/directory.dart';
import 'l10n/generated/app_localizations.dart';

void main() => runApp(const ShopApp());

class ShopApp extends StatefulWidget {
  const ShopApp({
    super.key,
    this.locale,
    this.androidOrigin = const String.fromEnvironment('SHOP_API_ORIGIN'),
    this.clientFactory,
    this.browserFactory,
  });
  final String androidOrigin;
  final http.Client Function()? clientFactory;
  final BrowserAuthApi Function()? browserFactory;
  final Locale? locale;

  @override
  State<ShopApp> createState() => _ShopAppState();
}

class _ShopAppState extends State<ShopApp> {
  Locale? _selected;

  @override
  Widget build(BuildContext context) => MaterialApp(
    locale: _selected ?? widget.locale,
    builder: (context, child) {
      final swahili = Localizations.localeOf(context).languageCode == 'sw';
      return Material(
        color: Theme.of(context).colorScheme.surface,
        child: SafeArea(
          bottom: false,
          child: Column(
            children: [
              Align(
                alignment: AlignmentDirectional.centerEnd,
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  child: TextButton.icon(
                    style: TextButton.styleFrom(
                      minimumSize: const Size(48, 48),
                    ),
                    onPressed: () => setState(() {
                      _selected = swahili
                          ? const Locale('en')
                          : const Locale('sw');
                    }),
                    icon: const Icon(Icons.language),
                    label: Text(AppLocalizations.of(context)!.switchLanguage),
                  ),
                ),
              ),
              Expanded(child: child!),
            ],
          ),
        ),
      );
    },
    supportedLocales: AppLocalizations.supportedLocales,
    localizationsDelegates: AppLocalizations.localizationsDelegates,
    onGenerateTitle: (context) => AppLocalizations.of(context)!.appTitle,
    theme: ThemeData(
      colorSchemeSeed: const Color(0xff00695c),
      visualDensity: VisualDensity.standard,
      iconButtonTheme: IconButtonThemeData(
        style: IconButton.styleFrom(minimumSize: const Size(48, 48)),
      ),
      materialTapTargetSize: MaterialTapTargetSize.padded,
    ),
    home: kIsWeb || widget.browserFactory != null
        ? BrowserLogin(create: widget.browserFactory ?? BrowserAuthApi.current)
        : defaultTargetPlatform == TargetPlatform.android
        ? widget.androidOrigin.isEmpty
              ? const _AndroidEntry()
              : AndroidLogin(
                  origin: widget.androidOrigin,
                  clientFactory: widget.clientFactory,
                  home: (load, products, write, workspace) => ShopHome(
                    load: load,
                    products: products,
                    write: write,
                    workspace: workspace,
                  ),
                )
        : const ShopTitle(),
  );
}

class _AndroidEntry extends StatefulWidget {
  const _AndroidEntry();

  @override
  State<_AndroidEntry> createState() => _AndroidEntryState();
}

class _AndroidEntryState extends State<_AndroidEntry> {
  final _lock = PinLock();
  final _session = const AndroidVault().hasSession();

  @override
  Widget build(BuildContext context) => FutureBuilder<bool>(
    future: _session,
    builder: (context, status) {
      if (status.hasError) {
        return ShopTitle(message: AppLocalizations.of(context)!.pinUnavailable);
      }
      if (status.connectionState != ConnectionState.done) {
        return const Scaffold(body: Center(child: CircularProgressIndicator()));
      }
      if (status.data != true) return const ShopTitle();
      return PinGate(lock: _lock, child: const ShopHome());
    },
  );
}

class ShopHome extends StatefulWidget {
  const ShopHome({
    super.key,
    this.load,
    this.products,
    this.write,
    this.workspace,
  });
  final CatalogWorkspace? workspace;
  final ProductWriter? write;
  final ProductLoader? products;
  final ShopLoader? load;

  @override
  State<ShopHome> createState() => _ShopHomeState();
}

class _ShopHomeState extends State<ShopHome> {
  bool _showShops = false;
  @override
  Widget build(BuildContext context) {
    final load = widget.load;
    final products = widget.products;
    final write = widget.write;
    final workspace = widget.workspace;
    if (load == null || products == null || write == null || workspace == null)
      return const ShopTitle();
    if (_showShops) {
      return ShopDirectory(
        load: load,
        products: products,
        write: write,
        workspace: workspace,
        onBack: () => setState(() => _showShops = false),
      );
    }
    return ShopTitle(onShops: () => setState(() => _showShops = true));
  }
}

class ShopTitle extends StatelessWidget {
  const ShopTitle({super.key, this.message, this.onShops});
  final VoidCallback? onShops;
  final String? message;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.storefront,
                  size: 56,
                  color: theme.colorScheme.primary,
                ),
                const SizedBox(height: 16),
                Text(
                  AppLocalizations.of(context)!.appTitle,
                  style: theme.textTheme.headlineSmall,
                  textAlign: TextAlign.center,
                ),
                if (onShops != null) ...[
                  const SizedBox(height: 24),
                  FilledButton.icon(
                    onPressed: onShops,
                    icon: const Icon(Icons.store),
                    label: Text(AppLocalizations.of(context)!.myShops),
                  ),
                ],
                if (message != null)
                  Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(message!, textAlign: TextAlign.center),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
