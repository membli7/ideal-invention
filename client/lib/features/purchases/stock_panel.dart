import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/cents.dart';
import '../shell/read_page.dart';
import 'adjustment.dart';
import 'adjustment_panel.dart';
import 'assignment.dart';
import 'deliveries.dart';
import 'delivery_panel.dart';
import 'history_panel.dart';
import 'order.dart';
import 'order_panel.dart';
import 'quantity.dart';
import 'stock_page.dart';
import 'supplier_panel.dart';
import 'suppliers.dart';

/// Keep the page in the signed-in widget tree. Never cache owner values.
class StockPanel extends StatefulWidget {
  const StockPanel({
    super.key,
    required this.shop,
    required this.name,
    required this.owner,
    required this.load,
    required this.adjust,
    this.order,
    this.history,
    this.deliveries,
    this.assignments,
    this.pick,
    required this.suppliers,
    required this.onBack,
    required this.onDenied,
  });

  final String shop, name;
  final bool owner;
  final Future<StockPage> Function(StockQuery) load;
  final Future<void> Function(Adjustment)? adjust;
  final Future<HistoryPage> Function(HistoryQuery)? history;
  final AssignmentDirectory? assignments;
  final DeliveryInbox? deliveries;
  final SupplierDirectory? suppliers;
  final Future<void> Function(OrderRequest)? order;
  final ValueChanged<StockItem>? pick;
  final VoidCallback onBack;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<StockPanel> createState() => _StockPanelState();
}

class _StockPanelState extends State<StockPanel> {
  PastPurchase? _resume;
  bool _history = false;
  bool _inbox = false;
  bool _purchasing = false;
  bool _showSuppliers = false;
  StockItem? _selected;
  StockPage? _page;
  String? _cursor;
  bool _low = false;
  bool _busy = false;
  Exception? _error;

  @override
  void initState() {
    super.initState();
    _open(null);
  }

  Future<void> _open(String? cursor, {bool? low}) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _page = null;
      _error = null;
      _cursor = cursor;
      _low = low ?? _low;
    });
    try {
      final page = await widget.load(
        StockQuery(widget.shop, owner: widget.owner, low: _low, cursor: cursor),
      );
      if (mounted) setState(() => _page = page);
    } on Exception catch (error) {
      if (!mounted) return;
      // A different role projection invalidates the old catalog permissions.
      if (error is AuthFailure &&
          const {null, 401, 403, 404}.contains(error.status)) {
        widget.onDenied(error);
        return;
      }
      setState(() => _error = error);
    } finally {
      _busy = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final labels = AppLocalizations.of(context)!;
    final inbox = widget.owner ? null : widget.deliveries;
    if (_inbox && inbox != null) {
      return DeliveryPanel(
        shop: widget.shop,
        inbox: inbox,
        stock: widget.load,
        onDenied: widget.onDenied,
        onClose: () {
          setState(() => _inbox = false);
          _open(null);
        },
      );
    }
    final directory = widget.suppliers;
    final order = widget.owner ? widget.order : null;
    final pick = widget.pick;
    final history = widget.owner ? widget.history : null;
    if (_history && history != null) {
      return HistoryPanel(
        shop: widget.shop,
        load: history,
        onDenied: widget.onDenied,
        onClose: () {
          setState(() => _history = false);
          _open(null);
        },
        onOpen: (saved) => setState(() {
          _resume = saved;
          _history = false;
          _purchasing = true;
        }),
      );
    }
    if (_purchasing && order != null && directory != null) {
      return OrderPanel(
        shop: widget.shop,
        write: order,
        resume: _resume,
        assignments: widget.assignments,
        suppliers: directory,
        onDenied: widget.onDenied,
        picker: (select, cancel) => StockPanel(
          shop: widget.shop,
          name: widget.name,
          owner: true,
          load: widget.load,
          adjust: null,
          suppliers: null,
          pick: select,
          onBack: cancel,
          onDenied: widget.onDenied,
        ),
        onClose: () {
          setState(() {
            _purchasing = false;
            _resume = null;
          });
          _open(null);
        },
      );
    }
    if (_showSuppliers && directory != null) {
      return SupplierPanel(
        shop: widget.shop,
        owner: widget.owner,
        directory: directory,
        onBack: () {
          setState(() => _showSuppliers = false);
          _open(null);
        },
        onDenied: widget.onDenied,
      );
    }
    final selected = _selected;
    final adjust = widget.owner ? widget.adjust : null;
    if (selected != null && adjust != null) {
      return AdjustmentPanel(
        item: selected,
        write: adjust,
        onDenied: widget.onDenied,
        onClose: (reload) {
          setState(() => _selected = null);
          if (reload) _open(null);
        },
      );
    }
    final page = _page;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(Icons.arrow_back),
          onPressed: _busy ? null : widget.onBack,
        ),
        title: Text(widget.name, overflow: TextOverflow.ellipsis),
        actions: [
          if (directory != null && page != null && !_busy)
            TextButton(
              onPressed: () => setState(() {
                _page = null;
                _showSuppliers = true;
              }),
              child: Text(labels.suppliersTitle),
            ),
        ],
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey((_cursor, _low)),
              padding: const EdgeInsets.all(16),
              children: [
                Text(
                  _low ? labels.lowStock : labels.stockTitle,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                if (inbox != null && page != null)
                  FilledButton(
                    onPressed: () => setState(() {
                      _page = null;
                      _inbox = true;
                    }),
                    child: Text(labels.myDeliveries),
                  ),
                if (order != null && directory != null && page != null)
                  FilledButton(
                    onPressed: () => setState(() {
                      _page = null;
                      _purchasing = true;
                    }),
                    child: Text(labels.newPurchase),
                  ),
                if (history != null &&
                    order != null &&
                    directory != null &&
                    page != null)
                  TextButton(
                    onPressed: () => setState(() {
                      _page = null;
                      _history = true;
                    }),
                    child: Text(labels.purchaseHistory),
                  ),
                if (widget.owner)
                  FilledButton.tonal(
                    onPressed: _busy ? null : () => _open(null, low: !_low),
                    child: Text(_low ? labels.allStock : labels.lowStock),
                  ),
                const SizedBox(height: 12),
                if (_busy) ...[
                  const LinearProgressIndicator(),
                  Text(labels.loadingStock),
                ] else if (page == null) ...[
                  Text(
                    _error is ShopOffline
                        ? labels.shopOffline
                        : labels.stockError,
                  ),
                  FilledButton(
                    onPressed: () => _open(_cursor),
                    child: Text(labels.retryLogin),
                  ),
                ] else ...[
                  if (page.stock.isEmpty) Text(labels.emptyStock),
                  for (final item in page.stock)
                    if (pick != null)
                      Card(
                        child: ListTile(
                          onTap: () => pick(item),
                          title: Text(
                            labels.localeName == 'sw'
                                ? item.nameSw
                                : item.nameEn,
                          ),
                          subtitle: Text(item.unit),
                        ),
                      )
                    else
                      _StockCard(
                        item: item,
                        owner: widget.owner,
                        onEdit: adjust == null
                            ? null
                            : () => setState(() => _selected = item),
                      ),
                  if (page.next != null)
                    FilledButton(
                      onPressed: () => _open(page.next),
                      child: Text(labels.nextShops),
                    ),
                  TextButton.icon(
                    onPressed: () => _open(null),
                    icon: const Icon(Icons.refresh),
                    label: Text(
                      _cursor == null ? labels.refreshStock : labels.firstShops,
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

class _StockCard extends StatelessWidget {
  const _StockCard({
    required this.item,
    required this.owner,
    required this.onEdit,
  });
  final VoidCallback? onEdit;
  final StockItem item;
  final bool owner;

  @override
  Widget build(BuildContext context) {
    final labels = AppLocalizations.of(context)!;
    final value = item.valueCents;
    final quantity = item.quantityThousandths;
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              labels.localeName == 'sw' ? item.nameSw : item.nameEn,
              style: theme.textTheme.titleMedium,
            ),
            Text(showQuantity(quantity, item.unit)),
            if (quantity < 0)
              Text(
                labels.negativeStock,
                style: TextStyle(color: theme.colorScheme.error),
              ),
            if (owner) ...[
              const SizedBox(height: 8),
              Text(labels.stockValue),
              Text(
                value == null
                    ? labels.unknownValue
                    : labels.kesAmount(formatStockCents(value)),
              ),
              if (onEdit != null)
                TextButton(onPressed: onEdit, child: Text(labels.adjustStock)),
            ],
          ],
        ),
      ),
    );
  }
}
