import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import 'barcode_camera.dart';

class ScanPanel extends StatefulWidget {
  const ScanPanel({
    super.key,
    this.camera,
    required this.onCancel,
    required this.onUse,
  });
  final BarcodeCamera? camera;
  final VoidCallback onCancel;
  final ValueChanged<String> onUse;

  @override
  State<ScanPanel> createState() => _ScanPanelState();
}

class _ScanPanelState extends State<ScanPanel> with WidgetsBindingObserver {
  late final BarcodeCamera _camera = widget.camera ?? DeviceCamera();
  bool _ready = false, _closed = false, _failed = false;
  String? _digits;
  Timer? _limit;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _limit = Timer(const Duration(seconds: 45), () => _finish(null));
    _start();
  }

  Future<void> _start() async {
    try {
      await _camera.start(_finish);
      if (!_closed && mounted) setState(() => _ready = true);
    } catch (_) {
      await _finish(null);
    }
  }

  Future<void> _finish(String? digits) async {
    if (_closed) return;
    _closed = true;
    _limit?.cancel();
    try {
      await _camera.stop();
    } catch (_) {
      digits = null;
    }
    if (mounted)
      setState(() {
        _digits = digits;
        _failed = digits == null;
      });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) _finish(null);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _finish(null);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final digits = _digits;
    return Material(
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(l.scanBarcode, style: Theme.of(context).textTheme.titleLarge),
          TextButton(onPressed: widget.onCancel, child: Text(l.enterManually)),
          if (digits != null) ...[
            Text(l.scanReview),
            Text(digits, style: Theme.of(context).textTheme.headlineSmall),
            FilledButton(
              onPressed: () => widget.onUse(digits),
              child: Text(l.useBarcode),
            ),
          ] else if (_failed)
            Text(l.scanUnavailable)
          else ...[
            Text(l.scanGuide),
            if (_ready && !_closed)
              Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(
                    maxHeight: 420,
                    maxWidth: 560,
                  ),
                  child: _camera.preview(),
                ),
              )
            else
              const LinearProgressIndicator(),
          ],
        ],
      ),
    );
  }
}
