import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/cents.dart';
import 'assignment.dart';
import 'assignment_panel.dart';
import 'order.dart';
import 'quantity.dart';
import 'stock_page.dart';
import 'supplier_panel.dart';
import 'suppliers.dart';

class OrderPanel extends StatefulWidget {
  const OrderPanel({
    super.key,
    required this.shop,
    required this.write,
    this.assignments,
    this.resume,
    required this.picker,
    required this.suppliers,
    required this.onDenied,
    required this.onClose,
  });
  final PastPurchase? resume;
  final AssignmentDirectory? assignments;
  final String shop;
  final Future<void> Function(OrderRequest) write;
  final Widget Function(ValueChanged<StockItem>, VoidCallback) picker;
  final SupplierDirectory suppliers;
  final ValueChanged<AuthFailure> onDenied;
  final VoidCallback onClose;

  @override
  State<OrderPanel> createState() => _OrderPanelState();
}

enum _Step {
  assign,
  draft,
  suppliers,
  products,
  line,
  review,
  sending,
  uncertain,
  rejected,
  saved,
}

class _OrderPanelState extends State<OrderPanel> {
  final _rows = <OrderLine>[];
  final _amount = TextEditingController(), _cost = TextEditingController();
  Supplier? _supplier;
  StockItem? _item;
  OrderRecord? _saved;
  OrderRequest? _request;
  _Step _step = _Step.draft;
  bool _invalid = false;

  @override
  void initState() {
    super.initState();
    _saved = widget.resume?.latest;
    if (_saved != null) _step = _Step.saved;
  }

  @override
  void dispose() {
    _amount.dispose();
    _cost.dispose();
    super.dispose();
  }

  void _go(_Step next) => setState(() {
    _invalid = false;
    _step = next;
  });

  void _draft() => _go(_Step.draft);

  void _add() {
    final item = _item;
    if (item == null || _step != _Step.line) return;
    try {
      final line = OrderLine(item, _amount.text, _cost.text);
      if (item.shopId != widget.shop || _rows.any((r) => r.item.id == item.id))
        throw const FormatException();
      _rows.add(line);
      _draft();
    } on FormatException {
      setState(() => _invalid = true);
    }
  }

  void _review() {
    try {
      _request = switch (_saved?.action) {
        null => OrderRequest.purchase(_rows, supplier: _supplier),
        OrderAction.purchase => _saved!.receipt(),
        OrderAction.receive => _saved!.reversal(),
        OrderAction.reverse => throw StateError(_step.name),
      };
      _go(_Step.review);
    } on FormatException {
      setState(() => _invalid = true);
    }
  }

  Future<void> _confirm() async {
    final request = _request;
    if (request == null ||
        !const {_Step.review, _Step.uncertain}.contains(_step))
      return;
    _go(_Step.sending);
    try {
      await widget.write(request);
      if (!mounted) return;
      _saved = request;
      _go(_Step.saved);
    } on Exception catch (error) {
      if (!mounted) return;
      if (error is AuthFailure) {
        if (const {401, 403, 404}.contains(error.status)) {
          widget.onDenied(error);
          return;
        }
        if (const {400, 409, 413}.contains(error.status)) {
          _go(_Step.rejected);
          return;
        }
      }
      _go(_Step.uncertain);
    }
  }

  void _back() {
    if (_step == _Step.line) return _draft();
    if (_step == _Step.review)
      return _go(_saved == null ? _Step.draft : _Step.saved);
    widget.onClose();
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final directory = widget.assignments;
    if (_step == _Step.assign && directory != null) {
      return AssignmentPanel(
        purchase: _saved!,
        directory: directory,
        onDenied: widget.onDenied,
        onCancel: () => _go(_Step.saved),
        onClose: widget.onClose,
      );
    }
    if (_step == _Step.products)
      return widget.picker((item) {
        _item = item;
        _amount.clear();
        _cost.clear();
        _go(_Step.line);
      }, _draft);
    if (_step == _Step.suppliers)
      return SupplierPanel(
        shop: widget.shop,
        owner: false,
        directory: widget.suppliers,
        onDenied: widget.onDenied,
        onBack: _draft,
        pick: (supplier) {
          _supplier = supplier;
          _draft();
        },
      );
    final editing = _step == _Step.draft;
    final item = _item;
    String label(StockItem product) =>
        l.localeName == 'sw' ? product.nameSw : product.nameEn;
    final request = _request ?? _saved;
    final past = widget.resume;
    return Scaffold(
      appBar: AppBar(
        title: Text(past == null ? l.newPurchase : l.purchaseHistory),
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: _step == _Step.sending ? null : _back,
          icon: const Icon(Icons.arrow_back),
        ),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey(_step),
              padding: const EdgeInsets.all(16),
              children: [
                if (_step == _Step.line && item != null) ...[
                  Text(
                    label(item),
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  TextField(
                    controller: _amount,
                    maxLength: 17,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    decoration: InputDecoration(
                      labelText: l.purchaseQuantity,
                      suffixText: item.unit,
                    ),
                  ),
                  TextField(
                    controller: _cost,
                    maxLength: 17,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    decoration: InputDecoration(labelText: l.purchaseCost),
                  ),
                  if (_invalid) Text(l.badLine),
                  FilledButton(onPressed: _add, child: Text(l.addLine)),
                ] else ...[
                  if (past != null) ...[
                    Text(past.id),
                    if (past.supplier != null) Text(past.supplier!),
                    if (past.latest.assignmentId != null) ...[
                      Text(l.deliveryReference),
                      SelectableText(past.latest.assignmentId!),
                    ],
                    for (final row in past.lines)
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                l.localeName == 'sw' ? row.nameSw : row.nameEn,
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              Text(showQuantity(row.thousandths, row.unit)),
                              Text(l.kesAmount(formatStockCents(row.cents))),
                            ],
                          ),
                        ),
                      ),
                  ],
                  if (_supplier != null)
                    ListTile(
                      title: Text(_supplier!.name),
                      trailing: editing
                          ? TextButton(
                              onPressed: () => setState(() => _supplier = null),
                              child: Text(l.removeLine),
                            )
                          : null,
                    ),
                  if (editing) ...[
                    TextButton(
                      onPressed: () => _go(_Step.suppliers),
                      child: Text(l.pickSupplier),
                    ),
                    if (_rows.length < 100)
                      FilledButton.tonal(
                        onPressed: () => _go(_Step.products),
                        child: Text(l.addPurchaseLine),
                      ),
                  ],
                  for (final line in _rows)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              label(line.item),
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            Text(
                              showQuantity(
                                line.thousandths.toInt(),
                                line.item.unit,
                              ),
                            ),
                            Text(l.kesAmount(formatStockCents(line.cents))),
                            if (editing)
                              TextButton(
                                onPressed: () =>
                                    setState(() => _rows.remove(line)),
                                child: Text(l.removeLine),
                              ),
                          ],
                        ),
                      ),
                    ),
                  if (editing) ...[
                    if (_invalid) Text(l.badLine),
                    if (_rows.isNotEmpty)
                      FilledButton(
                        onPressed: _review,
                        child: Text(l.reviewStock),
                      ),
                  ] else if (request != null) ...[
                    Text(l.orderTotal),
                    Text(
                      l.kesAmount(formatStockCents(request.totalCents)),
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 12),
                    if (_step == _Step.sending) const LinearProgressIndicator(),
                    if (_step == _Step.review || _step == _Step.uncertain) ...[
                      Text(switch (request.action) {
                        OrderAction.purchase => l.orderReview,
                        OrderAction.receive => l.orderReceiveReview,
                        OrderAction.reverse => l.orderReverseReview,
                      }),
                      if (_step == _Step.uncertain) Text(l.orderUnknown),
                      FilledButton(
                        onPressed: _confirm,
                        child: Text(
                          _step == _Step.uncertain
                              ? l.retryLogin
                              : l.confirmRevoke,
                        ),
                      ),
                      if (_step == _Step.review)
                        TextButton(
                          onPressed: _back,
                          child: Text(l.cancelRevoke),
                        ),
                    ],
                    if (_step == _Step.saved) ...[
                      Text(switch (_saved!.action) {
                        OrderAction.purchase => l.orderSaved,
                        OrderAction.receive => l.orderReceived,
                        OrderAction.reverse => l.orderReversed,
                      }),
                      if (_saved!.action == OrderAction.purchase)
                        FilledButton(
                          onPressed: _review,
                          child: Text(l.orderReceive),
                        ),
                      if (_saved!.action == OrderAction.purchase &&
                          _saved!.assignmentId == null &&
                          directory != null)
                        FilledButton.tonal(
                          onPressed: () => _go(_Step.assign),
                          child: Text(l.assignDelivery),
                        ),
                      if (_saved!.action == OrderAction.receive)
                        OutlinedButton(
                          onPressed: _review,
                          child: Text(l.orderReverse),
                        ),
                    ],
                    if (_step == _Step.rejected) Text(l.orderRejected),
                    if (_step == _Step.saved || _step == _Step.rejected)
                      TextButton(
                        onPressed: widget.onClose,
                        child: Text(l.backStock),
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
