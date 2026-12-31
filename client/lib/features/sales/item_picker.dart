import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../catalog/product_page.dart';
import '../catalog/product_query.dart';
import '../purchases/quantity.dart';
import '../shell/cents.dart';
import 'item_sale.dart';

class ItemPicker extends StatefulWidget {
  const ItemPicker({
    super.key,
    required this.shop,
    required this.load,
    required this.onDenied,
    required this.onCheckout,
    required this.initial,
  });
  final String shop;
  final List<SaleLine> initial;
  final Future<ProductPage> Function(ProductQuery) load;
  final ValueChanged<AuthFailure> onDenied;
  final ValueChanged<List<SaleLine>> onCheckout;
  @override
  State<ItemPicker> createState() => _PickerState();
}

class _PickerState extends State<ItemPicker> {
  final _search = TextEditingController();
  final _quantity = TextEditingController();
  final _discount = TextEditingController();
  late final _rows = widget.initial.toList();
  ProductPage? _page;
  ProductSummary? _selected;
  String? _term;
  bool _busy = false;
  bool _bad = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _search.dispose();
    _quantity.dispose();
    _discount.dispose();
    super.dispose();
  }

  Future<void> _load([String? cursor]) async {
    if (_busy) return;
    if (cursor == null) _term = _search.text.trim();
    setState(() {
      _busy = true;
      _page = null;
    });
    try {
      final page = await widget.load(
        ProductQuery(
          widget.shop,
          term: _term == '' ? null : _term,
          cursor: cursor,
        ),
      );
      if (!mounted) return;
      if (!page.canManage &&
          _rows.any((row) => row.discountCents > BigInt.zero)) {
        widget.onDenied(const AuthFailure(403));
        return;
      }
      setState(() => _page = page);
    } on Exception catch (e) {
      if (!mounted) return;
      if (e is AuthFailure && const {401, 403, 404}.contains(e.status)) {
        widget.onDenied(e);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _select(ProductSummary product) {
    final index = _rows.indexWhere((row) => row.product.id == product.id);
    setState(() {
      _bad = false;
      if (index >= 0) {
        try {
          _rows[index] = _rows[index].addUnit(product);
        } on FormatException {
          _bad = true;
        }
      } else {
        _selected = product;
        _quantity.text = '1';
        _discount.clear();
      }
    });
  }

  void _add(ProductSummary product) {
    if (_selected != product) return;
    try {
      final line = SaleLine(
        product,
        _quantity.text,
        discount: _discount.text.isEmpty ? '0' : _discount.text,
      );
      if (_rows.length >= 100 ||
          _rows.any((row) => row.product.id == product.id))
        throw const FormatException();
      setState(() {
        _rows.add(line);
        _selected = null;
        _bad = false;
      });
    } on FormatException {
      setState(() => _bad = true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    String name(ProductSummary p) => l.localeName == 'sw' ? p.nameSw : p.nameEn;
    String money(BigInt cents) => l.kesAmount(formatStockCents(cents));
    final page = _page;
    final selected = _selected;
    const decimal = TextInputType.numberWithOptions(decimal: true);
    return Scaffold(
      appBar: AppBar(
        title: Text(l.chooseItems),
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(Icons.arrow_back),
          onPressed: selected != null
              ? () => setState(() {
                  _selected = null;
                  _bad = false;
                })
              : _busy
              ? null
              : () => widget.onCheckout(List.unmodifiable(_rows)),
        ),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey(selected?.id),
              padding: const EdgeInsets.all(16),
              children: [
                if (selected != null) ...[
                  Text(
                    '${name(selected)} · ${money(BigInt.from(selected.sellPriceCents))} / ${selected.unit}',
                  ),
                  TextField(
                    controller: _quantity,
                    keyboardType: decimal,
                    decoration: InputDecoration(labelText: l.purchaseQuantity),
                  ),
                  if (page?.canManage == true)
                    TextField(
                      controller: _discount,
                      keyboardType: decimal,
                      decoration: InputDecoration(labelText: l.saleDiscount),
                    ),
                  if (_bad) Text(l.saleBadLine),
                  FilledButton(
                    onPressed: () => _add(selected),
                    child: Text(l.addLine),
                  ),
                ] else ...[
                  if (_bad) Text(l.saleBadLine),
                  if (_rows.isNotEmpty) ...[
                    FilledButton(
                      onPressed: _busy
                          ? null
                          : () => widget.onCheckout(List.unmodifiable(_rows)),
                      child: Text(l.saleCheckout),
                    ),
                    for (final row in _rows)
                      Wrap(
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(
                            '${name(row.product)} · ${showQuantity(row.thousandths, row.product.unit)} · ${money(row.total)}',
                          ),
                          TextButton(
                            onPressed: () => setState(() {
                              _rows.remove(row);
                              _bad = false;
                            }),
                            child: Text(l.removeLine),
                          ),
                        ],
                      ),
                  ],
                  TextField(
                    controller: _search,
                    maxLength: 120,
                    onSubmitted: (_) => _load(),
                    decoration: InputDecoration(
                      labelText: l.findProduct,
                      suffixIcon: IconButton(
                        icon: const Icon(Icons.search),
                        tooltip: l.searchProducts,
                        onPressed: _busy ? null : () => _load(),
                      ),
                    ),
                  ),
                  if (_busy)
                    const LinearProgressIndicator()
                  else if (page == null) ...[
                    Text(l.productError),
                    TextButton(
                      onPressed: () => _load(),
                      child: Text(l.retryLogin),
                    ),
                  ] else ...[
                    if (page.products.isEmpty) Text(l.noProducts),
                    for (final product in page.products)
                      ListTile(
                        title: Text(name(product)),
                        trailing: _rows.any((r) => r.product.id == product.id)
                            ? const Icon(Icons.add)
                            : null,
                        subtitle: Text(
                          '${money(BigInt.from(product.sellPriceCents))} / ${product.unit}',
                        ),
                        enabled:
                            _rows.length < 100 ||
                            _rows.any((row) => row.product.id == product.id),
                        onTap: () => _select(product),
                      ),
                    if (page.next != null)
                      TextButton(
                        onPressed: () => _load(page.next),
                        child: Text(l.nextShops),
                      ),
                  ],
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
