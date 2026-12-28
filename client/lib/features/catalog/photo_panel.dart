import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'photo_workspace.dart';
import 'product_page.dart';
import 'product_photo.dart';

class PhotoPanel extends StatefulWidget {
  const PhotoPanel({
    super.key,
    required this.shop,
    required this.name,
    required this.product,
    required this.workspace,
    required this.canManage,
    required this.onClose,
    required this.onDenied,
  });
  final String shop, name;
  final ProductSummary product;
  final PhotoWorkspace workspace;
  final bool canManage;
  final ValueChanged<bool> onClose;
  final ValueChanged<AuthFailure> onDenied;
  @override
  State<PhotoPanel> createState() => _PhotoPanelState();
}

class _PhotoPanelState extends State<PhotoPanel> {
  MemoryImage? _current, _preview;
  bool _reading = false, _failed = false;
  PhotoWorkspace get _work => widget.workspace;
  bool get _matching =>
      _work.forShop(widget.shop)?.id == widget.product.id && widget.canManage;

  @override
  void initState() {
    super.initState();
    _work.addListener(_changed);
    if (_matching) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _changed();
      });
    } else {
      _load();
    }
  }

  @override
  void dispose() {
    _work.removeListener(_changed);
    _current?.evict();
    _preview?.evict();
    super.dispose();
  }

  void _changed() {
    if (!_matching) {
      setState(() {});
      return;
    }
    final denied = _work.denied;
    if (denied != null) {
      _work.clear(widget.shop);
      widget.onDenied(denied);
      return;
    }
    if (_work.saved) {
      _close();
      return;
    }
    final bytes = _work.selection;
    if (bytes != _preview?.bytes) {
      _preview?.evict();
      _preview = bytes == null ? null : MemoryImage(bytes);
    }
    setState(() {});
  }

  void _close() {
    final reload = _matching && _work.attempted;
    if (_matching) _work.clear(widget.shop);
    widget.onClose(reload);
  }

  Future<void> _load() async {
    if (_reading) return;
    setState(() {
      _reading = true;
      _failed = false;
    });
    try {
      final data = await _work.read(
        ProductPhoto(widget.shop, widget.product.id),
      );
      if (mounted) _current = MemoryImage(data);
    } on AuthFailure catch (e) {
      if (!mounted) return;
      if (e.status == 401 || e.status == 403) {
        widget.onDenied(e);
        return;
      }
      _failed = e.status != 404;
    } on ShopOffline {
      _failed = true;
    } finally {
      if (mounted) setState(() => _reading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final product = widget.product;
    final problem = _matching ? _work.error : null;
    final busy = _reading || _matching && _work.busy;
    final attempted = _matching && _work.attempted;
    final image = _preview ?? _current;
    final owner = widget.canManage && product.version != null;
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: Text(l.productPhoto),
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text(widget.name),
                Text(
                  l.localeName == 'sw' ? product.nameSw : product.nameEn,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                if (product.barcode.isNotEmpty) Text(product.barcode),
                const SizedBox(height: 12),
                if (image != null)
                  Image(
                    image: image,
                    height: 180,
                    fit: BoxFit.contain,
                    errorBuilder: (_, _, _) => Text(l.photoFailed),
                  )
                else if (!busy)
                  Text(_failed ? l.photoFailed : l.photoAbsent),
                if (_preview != null)
                  Text(l.photoReview)
                else if (owner)
                  Text(l.photoLimits),
                if (problem != null)
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      switch (problem) {
                        PhotoError.invalid => l.photoInvalid,
                        PhotoError.tooLarge => l.photoTooLarge,
                        PhotoError.throttled => l.csvThrottle,
                        PhotoError.conflict => l.productConflict,
                        PhotoError.uncertain => l.productUnconfirmed,
                      },
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ),
                const SizedBox(height: 12),
                if (busy)
                  const LinearProgressIndicator()
                else ...[
                  if (_failed && _preview == null)
                    OutlinedButton(onPressed: _load, child: Text(l.retryLogin)),
                  if (owner && !attempted && (!_work.pending || _matching))
                    OutlinedButton(
                      onPressed: () => _work.choose(widget.shop, product),
                      child: Text(l.choosePhoto),
                    ),
                  if (owner &&
                      _preview != null &&
                      problem != PhotoError.conflict)
                    FilledButton(
                      onPressed: () => _work.save(widget.shop, product),
                      child: Text(attempted ? l.retryLogin : l.savePhoto),
                    ),
                  TextButton(
                    onPressed: _close,
                    child: Text(attempted ? l.reloadCatalog : l.cancelRevoke),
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
