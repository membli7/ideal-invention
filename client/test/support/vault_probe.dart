import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Read only a reserved test key after the application-level tests. The
/// production vault intentionally hides all plugin diagnostics.
Future<void> probeVault() async {
  const plugin = FlutterSecureStorage(
    aOptions: AndroidOptions(
      storageNamespace: 'shop_session_v1',
      resetOnError: false,
    ),
  );
  try {
    await plugin
        .read(key: 'integration_probe')
        .timeout(const Duration(seconds: 10));
  } on Exception catch (error) {
    throw StateError(vaultDiagnostic(error));
  }
}

// Only fixed class names and plugin source positions can reach CI. No
// platform messages, stack traces, key names, values or exception codes.
String vaultDiagnostic(Exception error) {
  if (error is MissingPluginException) return 'plugin registration';
  if (error is TimeoutException) return 'plugin timeout';
  if (error is! PlatformException) return 'client failure';
  final detail = error.details;
  if (detail is! String) return 'platform failure';
  final classes = RegExp(
    r'\b(?:IllegalArgumentException|IllegalStateException|SecurityException|'
    r'NullPointerException|ClassCastException|KeyStoreException|ProviderException|'
    r'InvalidKeyException|InvalidAlgorithmParameterException|NoSuchAlgorithmException|'
    r'NoClassDefFoundError|NoSuchMethodError|ClassNotFoundException|IOException|'
    r'KeyPermanentlyInvalidatedException|UnrecoverableKeyException)\b',
  );
  final sources = RegExp(
    r'\b(?:FlutterSecureStorage(?:Config|Plugin)?|NamespacedConfigSource|'
    r'StorageCipherFactory|KeyCipherImplementationRSAOAEP|StorageCipherImplementationGCM|'
    r'UpgradeInspector|MigrationBackup)\.java:[0-9]{1,4}\b',
  );
  final labels = <String>{
    for (final match in classes.allMatches(detail).take(4)) match[0]!,
    for (final match in sources.allMatches(detail).take(5)) match[0]!,
  };
  return labels.isEmpty ? 'platform failure' : labels.join(' ');
}
