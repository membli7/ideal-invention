import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import 'android_vault.dart';
import 'login_challenge.dart';

enum _Problem { phone, send, verify, storage }

class PhoneForm extends StatefulWidget {
  const PhoneForm({
    required this.session,
    required this.active,
    required this.localOnly,
    required this.onVerified,
    this.onSessionCheck,
  });
  final PhoneLogin session;
  final VoidCallback? onSessionCheck;
  final bool active;
  final bool localOnly;
  final VoidCallback onVerified;
  @override
  State<PhoneForm> createState() => _PhoneFormState();
}

class _PhoneFormState extends State<PhoneForm> with WidgetsBindingObserver {
  final _input = TextEditingController();
  LoginChallenge? _challenge;
  String? _lastPhone;
  bool _sent = false;
  bool _working = false;
  _Problem? _problem;
  int _generation = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Pause and resume can both occur before the next widget rebuild.
    if (state != AppLifecycleState.resumed) {
      _generation++;
      _input.clear();
      _problem = null;
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _input.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_working || !widget.active) return;
    final value = _input.text.trim();
    final generation = _generation;
    setState(() {
      _working = true;
      _problem = null;
    });
    try {
      if (_sent) {
        _input.clear();
        await widget.session.verify(_challenge!, value);
        if (!mounted) return;
        if (generation == _generation) {
          widget.onVerified();
        } else {
          widget.onSessionCheck?.call();
        }
      } else {
        if (value != _lastPhone) {
          _challenge = LoginChallenge(value);
          _lastPhone = value;
        }
        await widget.session.request(_challenge!);
        if (!mounted) return;
        _input.clear();
        _sent = true;
      }
    } on FormatException {
      _problem = _Problem.phone;
    } on AuthFailure catch (error) {
      // A lost verification reply may have already set a browser cookie.
      if (mounted &&
          (error.status == 403 ||
              (_sent && value.length == 6 && error.status == null))) {
        widget.onSessionCheck?.call();
      }
      _problem = _sent ? _Problem.verify : _Problem.send;
    } on VaultFailure {
      _problem = _Problem.storage;
    } finally {
      if (mounted) setState(() => _working = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.active) return const Scaffold();
    final l = AppLocalizations.of(context)!;
    final theme = Theme.of(context);
    final error = switch (_problem) {
      _Problem.phone => l.invalidPhone,
      _Problem.send => l.sendFailed,
      _Problem.verify => l.verifyFailed,
      _Problem.storage => l.loginUnavailable,
      null => null,
    };
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 360),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(
                    Icons.storefront,
                    size: 48,
                    color: theme.colorScheme.primary,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    l.appTitle,
                    style: theme.textTheme.headlineSmall,
                    textAlign: TextAlign.center,
                  ),
                  if (widget.localOnly)
                    Padding(
                      padding: const EdgeInsets.only(top: 16),
                      child: Text(l.localOnly),
                    ),
                  const SizedBox(height: 24),
                  TextField(
                    key: ValueKey(_sent),
                    controller: _input,
                    enabled: !_working,
                    obscureText: _sent,
                    keyboardType: _sent
                        ? TextInputType.number
                        : TextInputType.phone,
                    autocorrect: false,
                    enableSuggestions: false,
                    enableIMEPersonalizedLearning: false,
                    enableInteractiveSelection: !_sent,
                    inputFormatters: [
                      if (_sent) FilteringTextInputFormatter.digitsOnly,
                      LengthLimitingTextInputFormatter(_sent ? 6 : 24),
                    ],
                    decoration: InputDecoration(
                      labelText: _sent ? l.codeField : l.phoneField,
                      border: const OutlineInputBorder(),
                      errorText: error,
                      errorMaxLines: 4,
                    ),
                    onSubmitted: (_) => _submit(),
                  ),
                  const SizedBox(height: 16),
                  SizedBox(
                    height: 52,
                    child: FilledButton(
                      onPressed: _working ? null : _submit,
                      child: _working
                          ? const SizedBox.square(
                              dimension: 20,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : Text(_sent ? l.verifyCode : l.sendCode),
                    ),
                  ),
                  if (_sent)
                    TextButton(
                      onPressed: _working
                          ? null
                          : () => setState(() {
                              _input.clear();
                              _sent = false;
                              _challenge = null;
                              _lastPhone = null;
                              _problem = null;
                            }),
                      child: Text(l.newCode, textAlign: TextAlign.center),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
