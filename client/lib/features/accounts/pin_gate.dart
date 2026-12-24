import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import 'pin_lock.dart';

/// Mount once per authenticated session, with a fresh key on account change.
class PinGate extends StatefulWidget {
  const PinGate({
    super.key,
    required this.lock,
    required this.child,
    this.enroll = false,
    this.onSignOut,
  });
  final LocalLock lock;
  final Widget child;
  final bool enroll;
  final VoidCallback? onSignOut;
  @override
  State<PinGate> createState() => _PinGateState();
}

class _PinGateState extends State<PinGate> with WidgetsBindingObserver {
  final _field = TextEditingController();
  late bool _enroll = widget.enroll;
  String? _first;
  PinResult? _result;
  bool _mismatch = false;
  bool _working = false;
  int _version = 0;
  bool _active = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    if (!widget.enroll || widget.lock.isOpen) widget.lock.lock();
    _active =
        WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    setState(() {
      _active = state == AppLifecycleState.resumed;
      if (!_active) {
        _version++;
        widget.lock.lock();
        _first = null;
        _field.clear();
        _working = false;
        _mismatch = false;
        _result = null;
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    widget.lock.lock();
    _first = null;
    _field.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final pin = _field.text;
    if (!_active || _working || pin.length != 6) return;
    _field.clear();
    if (_enroll && _first == null) {
      setState(() {
        _mismatch = false;
        _result = null;
        _first = pin;
      });
      return;
    }
    if (_enroll && _first != pin) {
      setState(() {
        _first = null;
        _mismatch = true;
      });
      return;
    }
    _first = null;
    final version = _version;
    setState(() => _working = true);
    final result = await (_enroll
        ? widget.lock.enroll(pin)
        : widget.lock.unlock(pin));
    if (!mounted || version != _version) return;
    setState(() {
      _working = false;
      _result = result;
      if (result == PinResult.open && widget.lock.isOpen) _enroll = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (!_active) return const Scaffold();
    if (_result == PinResult.open && widget.lock.isOpen) return widget.child;
    final l = AppLocalizations.of(context)!;
    final message = _mismatch
        ? l.pinMismatch
        : switch (_result) {
            PinResult.invalid => l.pinInvalid,
            PinResult.exhausted => l.pinExhausted,
            PinResult.unavailable => l.pinUnavailable,
            PinResult.busy => l.pinBusy,
            _ => null,
          };
    final title = !_enroll
        ? l.enterPin
        : _first == null
        ? l.createPin
        : l.confirmPin;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 360),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.lock_outline,
                    size: 40,
                    color: Theme.of(context).colorScheme.primary,
                  ),
                  const SizedBox(height: 16),
                  Text(
                    title,
                    style: Theme.of(context).textTheme.headlineSmall,
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 24),
                  TextField(
                    controller: _field,
                    enabled: !_working,
                    obscureText: true,
                    keyboardType: TextInputType.number,
                    enableSuggestions: false,
                    autocorrect: false,
                    enableInteractiveSelection: false,
                    autofillHints: null,
                    enableIMEPersonalizedLearning: false,
                    inputFormatters: [
                      FilteringTextInputFormatter.digitsOnly,
                      LengthLimitingTextInputFormatter(6),
                    ],
                    decoration: InputDecoration(
                      labelText: l.pinField,
                      border: const OutlineInputBorder(),
                      errorText: message,
                      errorMaxLines: 3,
                    ),
                    onSubmitted: (_) => _submit(),
                  ),
                  const SizedBox(height: 16),
                  SizedBox(
                    height: 52,
                    child: ValueListenableBuilder(
                      valueListenable: _field,
                      builder: (context, value, child) => FilledButton(
                        onPressed: _working || value.text.length != 6
                            ? null
                            : _submit,
                        child: _working
                            ? const SizedBox.square(
                                dimension: 20,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : Text(_enroll ? l.continuePin : l.unlock),
                      ),
                    ),
                  ),
                  if (widget.onSignOut != null &&
                      (_result == PinResult.exhausted ||
                          _result == PinResult.unavailable))
                    TextButton(
                      onPressed: _working ? null : widget.onSignOut,
                      child: Text(l.signOut),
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
