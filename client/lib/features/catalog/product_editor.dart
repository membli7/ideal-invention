import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import 'barcode_camera.dart';
import 'scan_panel.dart';
import 'product_page.dart';
import 'product_write.dart';

typedef ProductWriter = Future<void> Function(ProductWrite change);

class ProductEditor extends StatefulWidget {
  const ProductEditor({
    super.key,
    this.createCamera,
    required this.shopId,
    required this.previous,
    required this.archive,
    required this.write,
    required this.onDismiss,
    required this.onReload,
    required this.onDenied,
  });
  final String shopId;
  final ProductSummary? previous;
  final bool archive;
  final BarcodeCamera Function()? createCamera;
  final ProductWriter write;
  final VoidCallback onDismiss, onReload;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<ProductEditor> createState() => _ProductEditorState();
}

enum _Problem { invalid, conflict, uncertain }

class _ProductEditorState extends State<ProductEditor> {
  late final List<TextEditingController> _fields;
  BarcodeCamera? _scanning;
  bool _busy = false;
  ProductWrite? _pending;
  _Problem? _problem;

  String _decimal(int value, int scale) {
    final digits = value.toString().padLeft(scale + 1, '0');
    final at = digits.length - scale;
    return '${digits.substring(0, at)}.${digits.substring(at)}';
  }

  @override
  void initState() {
    super.initState();
    final row = widget.previous;
    _fields = [
      for (final value in [
        row?.nameEn,
        row?.nameSw,
        row?.unit,
        row?.barcode,
        if (row == null) null else _decimal(row.sellPriceCents, 2),
        if (row == null) '0' else _decimal(row.reorderThousandths!, 3),
      ])
        TextEditingController(text: value),
    ];
  }

  @override
  void dispose() {
    for (final field in _fields) {
      field.dispose();
    }
    super.dispose();
  }

  ProductWrite _change() => widget.archive
      ? ProductWrite.archive(widget.shopId, widget.previous!)
      : ProductWrite.save(
          widget.shopId,
          previous: widget.previous,
          nameEn: _fields[0].text,
          nameSw: _fields[1].text,
          unit: _fields[2].text,
          barcode: _fields[3].text,
          price: _fields[4].text,
          reorder: _fields[5].text,
        );

  Future<void> _submit() async {
    if (_busy || _problem == _Problem.conflict) return;
    FocusScope.of(context).unfocus();
    try {
      _pending ??= _change();
    } on FormatException {
      setState(() => _problem = _Problem.invalid);
      return;
    }
    setState(() {
      _busy = true;
      _problem = null;
    });
    try {
      await widget.write(_pending!);
      if (mounted) widget.onReload();
    } on Exception catch (error) {
      if (!mounted) return;
      if (error is AuthFailure &&
          const {401, 403, 404}.contains(error.status)) {
        widget.onDenied(error);
        return;
      }
      setState(() {
        _busy = false;
        _problem = switch (error) {
          AuthFailure(status: 409) => _Problem.conflict,
          AuthFailure(status: 400) => _Problem.invalid,
          _ => _Problem.uncertain,
        };
        if (_problem == _Problem.invalid) _pending = null;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final camera = _scanning;
    if (camera != null) {
      return ScanPanel(
        camera: camera,
        onCancel: () => setState(() => _scanning = null),
        onUse: (code) => setState(() {
          _scanning = null;
          _fields[3].text = code;
        }),
      );
    }
    final l = AppLocalizations.of(context)!;
    final row = widget.previous;
    final heading = widget.archive
        ? l.archiveProduct
        : row == null
        ? l.addProduct
        : l.editProduct;
    final labels = [
      l.nameEnglish,
      l.nameSwahili,
      l.productUnit,
      l.optionalBarcode,
      l.priceKES,
      l.reorderLevel,
    ];
    final problem = _problem;
    return Scaffold(
      appBar: AppBar(automaticallyImplyLeading: false, title: Text(heading)),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (widget.archive) ...[
                    Text(
                      l.localeName == 'sw' ? row!.nameSw : row!.nameEn,
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    if (row.barcode.isNotEmpty) Text(row.barcode),
                    const SizedBox(height: 12),
                    Text(l.archivePrompt),
                  ] else
                    for (final (i, label) in labels.indexed)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 16),
                        child: TextField(
                          enabled: _pending == null,
                          controller: _fields[i],
                          decoration: InputDecoration(
                            labelText: label,
                            suffixIcon: i == 3 && _pending == null
                                ? IconButton(
                                    tooltip: l.scanBarcode,
                                    onPressed: () => setState(
                                      () => _scanning =
                                          widget.createCamera?.call() ??
                                          DeviceCamera(),
                                    ),
                                    icon: const Icon(Icons.barcode_reader),
                                  )
                                : null,
                            border: const OutlineInputBorder(),
                          ),
                          autocorrect: false,
                          enableSuggestions: false,
                          textInputAction: i == 5
                              ? TextInputAction.done
                              : TextInputAction.next,
                          keyboardType: i >= 4
                              ? const TextInputType.numberWithOptions(
                                  decimal: true,
                                )
                              : TextInputType.text,
                        ),
                      ),
                  if (problem != null)
                    Semantics(
                      liveRegion: true,
                      child: Text(
                        switch (problem) {
                          _Problem.invalid => l.invalidProduct,
                          _Problem.conflict => l.productConflict,
                          _Problem.uncertain => l.productUnconfirmed,
                        },
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  const SizedBox(height: 12),
                  if (_busy)
                    const LinearProgressIndicator()
                  else ...[
                    if (problem != _Problem.conflict)
                      FilledButton(
                        onPressed: _submit,
                        child: Text(
                          problem == _Problem.uncertain
                              ? l.retryLogin
                              : widget.archive
                              ? l.confirmRevoke
                              : l.saveProduct,
                        ),
                      ),
                    TextButton(
                      onPressed: _pending == null
                          ? widget.onDismiss
                          : widget.onReload,
                      child: Text(
                        _pending == null ? l.cancelRevoke : l.reloadCatalog,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
