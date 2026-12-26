import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'features/accounts/android_login.dart';
import 'features/accounts/android_vault.dart';
import 'features/accounts/browser_auth_api.dart';
import 'features/accounts/browser_login.dart';
import 'features/accounts/pin_gate.dart';
import 'features/accounts/pin_lock.dart';
import 'l10n/generated/app_localizations.dart';

void main() => runApp(const ShopApp());

class ShopApp extends StatelessWidget {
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
  Widget build(BuildContext context) => MaterialApp(
    locale: locale,
    supportedLocales: AppLocalizations.supportedLocales,
    localizationsDelegates: AppLocalizations.localizationsDelegates,
    onGenerateTitle: (context) => AppLocalizations.of(context)!.appTitle,
    theme: ThemeData(colorSchemeSeed: const Color(0xff00695c)),
    home: kIsWeb || browserFactory != null
        ? BrowserLogin(create: browserFactory ?? BrowserAuthApi.current)
        : defaultTargetPlatform == TargetPlatform.android
        ? androidOrigin.isEmpty
              ? const _AndroidEntry()
              : AndroidLogin(
                  origin: androidOrigin,
                  clientFactory: clientFactory,
                  child: const ShopHome(),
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

class ShopHome extends StatelessWidget {
  const ShopHome({super.key});

  @override
  Widget build(BuildContext context) => const ShopTitle();
}

class ShopTitle extends StatelessWidget {
  const ShopTitle({super.key, this.message});
  final String? message;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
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
              if (message != null)
                Padding(
                  padding: const EdgeInsets.all(16),
                  child: Text(message!, textAlign: TextAlign.center),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
