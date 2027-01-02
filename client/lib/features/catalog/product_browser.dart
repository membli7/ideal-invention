import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../ledger/opening_panel.dart';
import '../purchases/stock_panel.dart';
import '../sales/amount_panel.dart';
import '../shell/format.dart';
import '../shell/shop_page.dart';
import 'csv_panel.dart';
import 'photo_panel.dart';
import 'catalog_workspace.dart';
import 'product_editor.dart';
import 'barcode_camera.dart';
import 'scan_panel.dart';
import 'product_page.dart';
import 'product_query.dart';

typedef ProductLoader = Future<ProductPage> Function(ProductQuery query);

class ProductBrowser extends StatefulWidget {
  const ProductBrowser({
    super.key,
    this.createCamera,
    required this.shopId,
    required this.name,
    required this.load,
    required this.write,
    this.workspace,
    required this.onBack,
    required this.onDenied,
  });
  final String shopId, name;
  final ProductLoader load;
  final BarcodeCamera Function()? createCamera;
  final ProductWriter write;
  final CatalogWorkspace? workspace;
  final VoidCallback onBack;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<ProductBrowser> createState() => _ProductBrowserState();
}

class _ProductBrowserState extends State<ProductBrowser> {
  final _input = TextEditingController();
  ProductSummary? _photo;
  bool _barcode = false;
  bool _selling = false;
  bool _ledger = false;
  bool _stock = false;
  BarcodeCamera? _scanning;
  bool _busy = false;
  ({ProductSummary? row, bool archive})? _editor;
  void _edit(ProductSummary? row, {bool archive = false}) {
    if (_busy || _applied.archived || _page?.canManage != true) return;
    setState(() => _editor = (row: row, archive: archive));
  }

  ProductPage? _page;
  Exception? _error;
  late ProductQuery _applied;

  @override
  void initState() {
    super.initState();
    _open(ProductQuery(widget.shopId));
  }

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  Future<void> _open(ProductQuery query) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _applied = query;
      _page = null;
      _error = null;
    });
    try {
      final page = await widget.load(query);
      if (!mounted) return;
      if (!page.canManage) widget.workspace?.clear(widget.shopId);
      setState(() => _page = page);
    } on Exception catch (error) {
      if (!mounted) return;
      if (error is AuthFailure &&
          const {401, 403, 404}.contains(error.status)) {
        widget.workspace?.clear(widget.shopId);
        widget.onDenied(error);
      } else {
        setState(() => _error = error);
      }
    } finally {
      _busy = false;
    }
  }

  void _reload() {
    _editor = null;
    _input.clear();
    _barcode = false;
    _open(ProductQuery(widget.shopId));
  }

  void _search() {
    FocusScope.of(context).unfocus();
    final value = _input.text.trim();
    _open(
      ProductQuery(
        widget.shopId,
        archived: _applied.archived,
        term: !_barcode && value.isNotEmpty ? value : null,
        barcode: _barcode && value.isNotEmpty ? value : null,
      ),
    );
  }

  void _move(String? cursor, {bool? archived}) => _open(
    ProductQuery(
      widget.shopId,
      archived: archived ?? _applied.archived,
      term: _applied.term,
      barcode: _applied.barcode,
      cursor: cursor,
    ),
  );

  @override
  Widget build(BuildContext context) {
    final camera = _scanning;
    if (camera != null) {
      return ScanPanel(
        camera: camera,
        onCancel: () => setState(() => _scanning = null),
        onUse: (code) => setState(() {
          _scanning = null;
          _input.text = code;
          _barcode = true;
        }),
      );
    }
    final l = AppLocalizations.of(context)!;
    final sell = widget.workspace?.postAmount;
    if (_selling && sell != null && _page != null) {
      return AmountPanel(
        key: ValueKey(widget.shopId),
        shop: widget.shopId,
        name: widget.name,
        post: sell,
        customers: _page!.canManage ? widget.workspace?.customers : null,
        receipt: widget.workspace?.receipt,
        load: widget.load,
        postItems: widget.workspace?.postItems,
        previewReturn: _page!.canManage
            ? widget.workspace?.previewReturn
            : null,
        postReturn: _page!.canManage ? widget.workspace?.postReturn : null,
        onBack: () => setState(() => _selling = false),
        onDenied: (error) {
          widget.workspace?.clear(widget.shopId);
          widget.onDenied(error);
        },
      );
    }
    final openings = widget.workspace?.openings;
    final post = widget.workspace?.postOpening;
    final ledgerAvailable =
        _page?.canManage == true && openings != null && post != null;
    if (_ledger && ledgerAvailable) {
      return OpeningPanel(
        key: ValueKey(widget.shopId),
        shop: widget.shopId,
        name: widget.name,
        load: openings,
        post: post,
        onBack: () {
          _ledger = false;
          _reload();
        },
        onDenied: (error) {
          widget.workspace?.clear(widget.shopId);
          widget.onDenied(error);
        },
      );
    }
    final stock = widget.workspace?.stock;
    if (_stock && stock != null && _page != null) {
      return StockPanel(
        key: ValueKey((widget.shopId, _page!.canManage)),
        shop: widget.shopId,
        name: widget.name,
        owner: _page!.canManage,
        load: stock,
        adjust: widget.workspace?.adjust,
        order: widget.workspace?.order,
        history: widget.workspace?.history,
        deliveries: widget.workspace?.deliveries,
        assignments: widget.workspace?.assignments,
        suppliers: widget.workspace?.suppliers,
        onBack: () {
          _stock = false;
          _reload();
        },
        onDenied: (failure) {
          widget.workspace?.clear(widget.shopId);
          widget.onDenied(failure);
        },
      );
    }
    final photos = widget.workspace?.photos;
    final imports = widget.workspace?.csv;
    final photo = _photo ?? photos?.forShop(widget.shopId);
    if (photo != null &&
        photos != null &&
        _page != null &&
        !_applied.archived) {
      return PhotoPanel(
        shop: widget.shopId,
        name: widget.name,
        product: photo,
        workspace: photos,
        canManage: _page!.canManage,
        onClose: (reload) {
          _photo = null;
          if (reload) {
            _reload();
          } else {
            setState(() {});
          }
        },
        onDenied: (failure) {
          widget.workspace?.clear(widget.shopId);
          widget.onDenied(failure);
        },
      );
    }
    final draft = imports?.forShop(widget.shopId);
    if (draft != null && _page?.canManage == true && !_applied.archived) {
      void close() {
        imports!.clear(widget.shopId);
        if (draft.attempted) {
          _reload();
        } else {
          setState(() {});
        }
      }

      return CsvPanel(
        name: widget.name,
        draft: draft,
        onBack: close,
        onSaved: close,
        onDenied: (err) {
          imports!.clear(widget.shopId);
          widget.onDenied(err);
        },
      );
    }
    final editor = _editor;
    if (editor != null)
      return ProductEditor(
        shopId: widget.shopId,
        createCamera: widget.createCamera,
        previous: editor.row,
        archive: editor.archive,
        write: widget.write,
        onDenied: widget.onDenied,
        onDismiss: () => setState(() => _editor = null),
        onReload: _reload,
      );
    final format = ShopFormat.of(context);
    final page = _page;
    final error = _error;
    final busy = _busy;
    final filter = _applied.term ?? _applied.barcode;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(Icons.arrow_back),
          onPressed: widget.onBack,
        ),
        title: Text(widget.name, overflow: TextOverflow.ellipsis),
        actions: [
          if (ledgerAvailable && !busy)
            IconButton(
              tooltip: l.openingTitle,
              icon: const Icon(Icons.account_balance_wallet_outlined),
              onPressed: () {
                FocusScope.of(context).unfocus();
                setState(() => _ledger = true);
              },
            ),
          if (stock != null && page != null && !busy)
            TextButton(
              onPressed: () {
                FocusScope.of(context).unfocus();
                setState(() => _stock = true);
              },
              child: Text(l.stockTitle),
            ),
        ],
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey(_applied),
              padding: const EdgeInsets.all(16),
              children: [
                if (sell != null && page != null && !busy && !_applied.archived)
                  FilledButton(
                    onPressed: () {
                      FocusScope.of(context).unfocus();
                      setState(() => _selling = true);
                    },
                    child: Text(l.saleTitle),
                  ),
                Wrap(
                  alignment: WrapAlignment.spaceBetween,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 8,
                  children: [
                    Text(
                      l.products,
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    if (page?.canManage == true)
                      FilterChip(
                        selected: _applied.archived,
                        label: Text(l.archivedProducts),
                        onSelected: (value) => _move(null, archived: value),
                      )
                    else if (_applied.archived)
                      Text(l.archivedProducts),
                    FilterChip(
                      label: Text(l.barcode),
                      selected: _barcode,
                      onSelected: busy
                          ? null
                          : (value) => setState(() {
                              _barcode = value;
                              _input.clear();
                            }),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _input,
                  enabled: !busy,
                  autocorrect: false,
                  enableSuggestions: false,
                  textInputAction: TextInputAction.search,
                  onSubmitted: (_) => _search(),
                  decoration: InputDecoration(
                    border: const OutlineInputBorder(),
                    labelText: _barcode ? l.barcode : l.findProduct,
                    prefixIcon: busy
                        ? null
                        : IconButton(
                            tooltip: l.scanBarcode,
                            onPressed: () => setState(
                              () => _scanning =
                                  widget.createCamera?.call() ?? DeviceCamera(),
                            ),
                            icon: const Icon(Icons.barcode_reader),
                          ),
                    suffixIcon: IconButton(
                      tooltip: l.searchProducts,
                      onPressed: busy ? null : _search,
                      icon: const Icon(Icons.search),
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                if (busy) ...[
                  const LinearProgressIndicator(),
                  Text(l.loadingProducts),
                ] else if (page == null) ...[
                  Text(error is ShopOffline ? l.shopOffline : l.productError),
                  FilledButton(
                    onPressed: () => _open(_applied),
                    child: Text(l.retryLogin),
                  ),
                ] else ...[
                  if (filter != null)
                    Text(filter, style: Theme.of(context).textTheme.labelLarge),
                  if (page.canManage && !_applied.archived)
                    FilledButton.icon(
                      onPressed: () => _edit(null),
                      icon: const Icon(Icons.add),
                      label: Text(l.addProduct),
                    ),
                  if (page.canManage && !_applied.archived && imports != null)
                    if (imports.pending)
                      Text(l.csvOtherShop)
                    else
                      OutlinedButton.icon(
                        onPressed: () =>
                            setState(() => imports.start(widget.shopId)),
                        icon: const Icon(Icons.upload_file),
                        label: Text(l.importCsv),
                      ),
                  if (page.products.isEmpty)
                    Text(
                      filter == null && _applied.cursor == null
                          ? l.emptyProducts
                          : l.noProducts,
                    ),
                  for (final item in page.products)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              l.localeName == 'sw' ? item.nameSw : item.nameEn,
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            Wrap(
                              spacing: 8,
                              children: [
                                Text(
                                  format.kes(item.sellPriceCents),
                                  style: TextStyle(
                                    color: Theme.of(context)
                                        .colorScheme
                                        .primary,
                                  ),
                                ),
                                Text(item.unit),
                              ],
                            ),
                            if (item.barcode.isNotEmpty) Text(item.barcode),
                            if (!_applied.archived)
                              Wrap(
                                children: [
                                  if (photos != null)
                                    TextButton.icon(
                                      onPressed: () =>
                                          setState(() => _photo = item),
                                      icon: const Icon(Icons.photo_outlined),
                                      label: Text(l.productPhoto),
                                    ),
                                  if (page.canManage)
                                    TextButton(
                                      onPressed: () => _edit(item),
                                      child: Text(l.editProduct),
                                    ),
                                  if (page.canManage)
                                    TextButton(
                                      onPressed: () =>
                                          _edit(item, archive: true),
                                      child: Text(l.archiveProduct),
                                    ),
                                ],
                              ),
                          ],
                        ),
                      ),
                    ),
                  if (page.next != null)
                    FilledButton(
                      onPressed: () => _move(page.next),
                      child: Text(l.nextShops),
                    ),
                  TextButton.icon(
                    onPressed: () => _move(null),
                    icon: const Icon(Icons.refresh),
                    label: Text(
                      _applied.cursor == null
                          ? l.refreshProducts
                          : l.firstShops,
                    ),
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
