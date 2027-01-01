import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/cents.dart';
import '../catalog/product_page.dart';
import '../catalog/product_query.dart';
import '../purchases/quantity.dart';
import 'amount_sale.dart';
import 'item_picker.dart';
import 'item_return.dart';
import 'item_sale.dart';
import 'receipt.dart';
import 'receipt_view.dart';
import 'return_panel.dart';
import 'sale_values.dart';

class AmountPanel extends StatefulWidget {
  const AmountPanel({
    super.key,
    required this.shop,
    required this.name,
    required this.post,
    required this.load,
    this.postItems,
    this.postReturn,
    this.receipt,
    required this.onBack,
    required this.onDenied,
  });
  final String shop, name;
  final Future<void> Function(AmountSale) post;
  final Future<void> Function(ItemSale)? postItems;
  final Future<void> Function(ItemReturn)? postReturn;
  final Future<ProductPage> Function(ProductQuery) load;
  final Future<SaleReceipt> Function(ReceiptQuery)? receipt;
  final VoidCallback onBack;
  final ValueChanged<AuthFailure> onDenied;
  @override
  State<AmountPanel> createState() => _AmountPanelState();
}

enum _Tender { cash, mpesa, split }

enum _Stage { entry, invalid, sending, uncertain, saved, conflict }

class _AmountPanelState extends State<AmountPanel> {
  final _amount = TextEditingController();
  final _cash = TextEditingController();
  _Tender _tender = _Tender.cash;
  _Stage _stage = _Stage.entry;
  SaleRequest? _sale;
  List<SaleLine>? _lines;
  bool _picking = false;
  bool _finding = false;
  (SaleReceipt, ReceiptLine)? _returning;

  @override
  void dispose() {
    _amount.dispose();
    _cash.dispose();
    super.dispose();
  }

  void _reset() {
    _finding = false;
    _returning = null;
    _lines = null;
    _picking = false;
    _amount.clear();
    _cash.clear();
    _sale = null;
    _tender = _Tender.cash;
    _stage = _Stage.entry;
  }

  Future<void> _save() async {
    if (!const {
      _Stage.entry,
      _Stage.invalid,
      _Stage.uncertain,
    }.contains(_stage))
      return;
    final retry = _stage == _Stage.uncertain;
    FocusScope.of(context).unfocus();
    try {
      final lines = _lines;
      _sale ??= lines != null
          ? switch (_tender) {
              _Tender.cash => ItemSale.cash(widget.shop, lines),
              _Tender.mpesa => ItemSale.mpesa(widget.shop, lines),
              _Tender.split => ItemSale.split(widget.shop, lines, _cash.text),
            }
          : switch (_tender) {
              _Tender.cash => AmountSale.cash(widget.shop, _amount.text),
              _Tender.mpesa => AmountSale.mpesa(widget.shop, _amount.text),
              _Tender.split => AmountSale.split(
                widget.shop,
                _amount.text,
                _cash.text,
              ),
            };
    } on FormatException {
      setState(() => _stage = _Stage.invalid);
      return;
    }
    setState(() => _stage = _Stage.sending);
    try {
      final request = _sale!;
      if (request is ItemSale) {
        await widget.postItems!(request);
      } else {
        await widget.post(request as AmountSale);
      }
      if (mounted) setState(() => _stage = _Stage.saved);
    } on Exception catch (e) {
      if (!mounted) return;
      if (e is AuthFailure && const {401, 403, 404}.contains(e.status)) {
        setState(_reset);
        widget.onDenied(e);
        return;
      }
      // Only an explicit rejection of the first POST makes editing safe.
      // A rejected retry cannot rule out a previously committed receipt.
      if (!retry &&
          e is AuthFailure &&
          const {400, 413, 415}.contains(e.status)) {
        setState(() {
          _sale = null;
          _stage = _Stage.invalid;
        });
        return;
      }
      setState(
        () => _stage = e is AuthFailure && e.status == 409
            ? _Stage.conflict
            : _Stage.uncertain,
      );
    }
  }

  Widget _field(TextEditingController controller, String label) => TextField(
    controller: controller,
    onChanged: (_) => setState(() {}),
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label),
  );

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final sale = _sale;
    final lines = _lines;
    final selected = _returning;
    final postReturn = widget.postReturn;
    if (selected != null && postReturn != null) {
      return ReturnPanel(
        receipt: selected.$1,
        line: selected.$2,
        post: postReturn,
        onBack: () => setState(() => _returning = null),
        onNew: () => setState(_reset),
        onDenied: (error) {
          setState(_reset);
          widget.onDenied(error);
        },
      );
    }
    if (_picking) {
      return ItemPicker(
        shop: widget.shop,
        load: widget.load,
        initial: lines ?? const [],
        onDenied: widget.onDenied,
        onCheckout: (rows) => setState(() {
          if (rows.isNotEmpty || _lines != null) {
            _amount.clear();
            _cash.clear();
            _tender = _Tender.cash;
          }
          _lines = rows.isEmpty ? null : rows;
          _picking = false;
          _stage = _Stage.entry;
        }),
      );
    }
    final loadReceipt = widget.receipt;
    final finding = _finding && postReturn != null && loadReceipt != null;
    final labels = {
      _Tender.cash: l.openingCash,
      _Tender.mpesa: l.openingMpesa,
      _Tender.split: l.saleSplit,
    };
    String money(BigInt cents) => l.kesAmount(formatStockCents(cents));
    return Scaffold(
      appBar: AppBar(
        title: Text(
          finding ? l.findReceipt : l.saleTitle,
          overflow: TextOverflow.ellipsis,
        ),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: _stage == _Stage.sending || _stage == _Stage.uncertain
              ? null
              : finding
              ? () => setState(() => _finding = false)
              : widget.onBack,
        ),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text(
                  widget.name,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 12),
                if (finding)
                  ReceiptView(
                    key: ValueKey(widget.shop),
                    shop: widget.shop,
                    sale: null,
                    load: loadReceipt,
                    onReturn: (data, line) =>
                        setState(() => _returning = (data, line)),
                    onDenied: widget.onDenied,
                  )
                else if (sale == null) ...[
                  Wrap(
                    alignment: WrapAlignment.center,
                    spacing: 8,
                    children: [
                      if (widget.postItems != null)
                        OutlinedButton(
                          onPressed: () => setState(() => _picking = true),
                          child: Text(l.chooseItems),
                        ),
                      if (lines == null &&
                          postReturn != null &&
                          loadReceipt != null)
                        OutlinedButton(
                          onPressed:
                              _amount.text.isNotEmpty ||
                                  (_tender == _Tender.split &&
                                      _cash.text.isNotEmpty)
                              ? null
                              : () {
                                  FocusScope.of(context).unfocus();
                                  setState(() => _finding = true);
                                },
                          child: Text(l.findReceipt),
                        ),
                    ],
                  ),
                  if (lines == null)
                    _field(_amount, l.saleAmount)
                  else ...[
                    Text(
                      money(
                        lines.fold<BigInt>(
                          BigInt.zero,
                          (value, line) => value + line.total,
                        ),
                      ),
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    for (final line in lines)
                      Text(
                        '${l.localeName == "sw" ? line.product.nameSw : line.product.nameEn} · ${showQuantity(line.thousandths, line.product.unit)} · ${money(line.total)}',
                      ),
                  ],
                  Wrap(
                    spacing: 8,
                    children: [
                      for (final t in _Tender.values)
                        ChoiceChip(
                          label: Text(labels[t]!),
                          selected: _tender == t,
                          onSelected: (_) => setState(() {
                            _tender = t;
                            _stage = _Stage.entry;
                          }),
                        ),
                    ],
                  ),
                  if (_tender == _Tender.split) _field(_cash, l.saleCashPart),
                  if (_stage == _Stage.invalid)
                    Text(
                      lines == null ? l.saleInvalid : l.saleCheckItems,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  const SizedBox(height: 12),
                  FilledButton(onPressed: _save, child: Text(l.saleRecord)),
                  const SizedBox(height: 12),
                  if (lines == null || _stage != _Stage.invalid)
                    Text(lines == null ? l.saleHelp : l.saleCheckItems),
                ] else ...[
                  Text(
                    money(sale.total),
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  if (sale.cashCents > BigInt.zero)
                    Text('${l.openingCash} · ${money(sale.cashCents)}'),
                  if (sale.mpesaCents > BigInt.zero)
                    Text('${l.openingMpesa} · ${money(sale.mpesaCents)}'),
                  const SizedBox(height: 16),
                  if (_stage == _Stage.sending) const LinearProgressIndicator(),
                  if (_stage == _Stage.saved) ...[
                    Text(l.saleSaved),
                    FilledButton(
                      onPressed: () => setState(_reset),
                      child: Text(l.saleNext),
                    ),
                  ],
                  if (_stage == _Stage.uncertain) ...[
                    Text(l.orderUnknown),
                    FilledButton(onPressed: _save, child: Text(l.retryLogin)),
                  ],
                  if (_stage == _Stage.conflict) Text(l.saleConflict),
                  SelectableText(sale.id),
                  if (_stage == _Stage.saved && widget.receipt != null)
                    ReceiptView(
                      key: ValueKey(sale.id),
                      shop: widget.shop,
                      sale: sale,
                      load: widget.receipt!,
                      onReturn: postReturn == null
                          ? null
                          : (data, line) =>
                                setState(() => _returning = (data, line)),
                      onDenied: widget.onDenied,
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
