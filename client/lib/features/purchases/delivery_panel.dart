import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'deliveries.dart';
import 'delivery_counts.dart';
import 'quantity.dart';
import 'stock_page.dart';

class DeliveryPanel extends StatefulWidget {
  const DeliveryPanel({
    super.key,
    required this.shop,
    required this.inbox,
    required this.stock,
    required this.onDenied,
    required this.onClose,
  });
  final String shop;
  final DeliveryInbox inbox;
  final Future<StockPage> Function(StockQuery) stock;
  final ValueChanged<AuthFailure> onDenied;
  final VoidCallback onClose;

  @override
  State<DeliveryPanel> createState() => _DeliveryPanelState();
}

enum _View {
  loading,
  list,
  failed,
  count,
  review,
  sending,
  unknown,
  rejected,
  confirmed,
}

class _DeliveryPanelState extends State<DeliveryPanel> {
  _View _view = _View.loading;
  String? _cursor;
  DeliveryPage? _page;
  DeliveryCounts? _counts;
  String? _reference;
  DeliveryReceipt? _receipt;
  final _inputs = <TextEditingController>[];
  bool _invalid = false;
  bool _offline = false;

  @override
  void initState() {
    super.initState();
    _load(null);
  }

  void _clear() {
    for (final input in _inputs) {
      input.dispose();
    }
    _inputs.clear();
    _counts = null;
    _reference = null;
    _receipt = null;
    _invalid = false;
  }

  @override
  void dispose() {
    _clear();
    super.dispose();
  }

  void _fail(Exception error, {bool write = false}) {
    if (!mounted) return;
    if (error is AuthFailure && const {401, 403, 404}.contains(error.status)) {
      widget.onDenied(error);
      return;
    }
    setState(() {
      _offline = error is ShopOffline;
      if (!write) {
        _view = _View.failed;
      } else if (error is AuthFailure &&
          const {400, 409, 413}.contains(error.status)) {
        _view = _View.rejected;
      } else {
        _view = _View.unknown;
      }
    });
  }

  Future<void> _load(String? cursor) async {
    setState(() {
      _clear();
      _view = _View.loading;
      _cursor = cursor;
      _page = null;
    });
    try {
      final page = await widget.inbox.load(
        DeliveryQuery(widget.shop, cursor: cursor),
      );
      if (!mounted) return;
      setState(() {
        _page = page;
        _view = _View.list;
      });
    } on Exception catch (error) {
      _fail(error);
    }
  }

  Future<void> _open(Delivery delivery) async {
    if (_view != _View.list || delivery.confirmedByMe) return;
    setState(() {
      _view = _View.loading;
      _page = null;
    });
    try {
      final counts = await DeliveryCounts.resolve(delivery, (query) {
        if (!mounted) throw const AuthFailure();
        return widget.stock(query);
      });
      if (!mounted) return;
      setState(() {
        _counts = counts;
        _reference = delivery.id;
        _inputs.addAll(counts.lines.map((_) => TextEditingController()));
        _view = _View.count;
      });
    } on Exception catch (error) {
      _fail(error);
    }
  }

  void _review() {
    if (_view != _View.count) return;
    FocusScope.of(context).unfocus();
    try {
      final receipt = _counts!.review([
        for (final input in _inputs) input.text,
      ]);
      setState(() {
        _receipt = receipt;
        _view = _View.review;
        _invalid = false;
      });
    } on FormatException {
      setState(() => _invalid = true);
    }
  }

  Future<void> _send() async {
    if (_view != _View.review && _view != _View.unknown) return;
    setState(() => _view = _View.sending);
    try {
      await widget.inbox.receive(_receipt!);
      if (mounted) setState(() => _view = _View.confirmed);
    } on Exception catch (error) {
      _fail(error, write: true);
    }
  }

  void _back() {
    if (_view == _View.review) {
      setState(() {
        _receipt = null;
        _view = _View.count;
      });
    } else if (_view == _View.count) {
      _load(_cursor);
    } else {
      widget.onClose();
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final page = _page;
    final counts = _counts;
    final busy = _view == _View.loading || _view == _View.sending;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.myDeliveries),
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: busy ? null : _back,
          icon: const Icon(Icons.arrow_back),
        ),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey((_view, _cursor)),
              padding: const EdgeInsets.all(16),
              children: [
                if (busy) const LinearProgressIndicator(),
                if (_reference != null) Text(_reference!),
                if (_view == _View.loading) Text(l.deliveryLoading),
                if (_view == _View.failed) ...[
                  Text(_offline ? l.shopOffline : l.deliveryLoadFailed),
                  FilledButton(
                    onPressed: () => _load(_cursor),
                    child: Text(l.deliveryRefresh),
                  ),
                ],
                if (_view == _View.list && page != null) ...[
                  Text(
                    page.deliveries.isEmpty ? l.deliveryEmpty : l.deliveryHelp,
                  ),
                  for (final entry in page.deliveries)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(entry.id),
                            if (entry.confirmedByMe)
                              Text(l.confirmedDelivery)
                            else
                              FilledButton.tonal(
                                onPressed: () => _open(entry),
                                child: Text(l.countDelivery),
                              ),
                          ],
                        ),
                      ),
                    ),
                  if (page.next != null)
                    FilledButton(
                      onPressed: () => _load(page.next),
                      child: Text(l.nextShops),
                    ),
                  TextButton(
                    onPressed: () => _load(null),
                    child: Text(
                      _cursor == null ? l.deliveryRefresh : l.firstShops,
                    ),
                  ),
                ],
                if (counts != null &&
                    const {
                      _View.count,
                      _View.review,
                      _View.unknown,
                    }.contains(_view)) ...[
                  if (_view == _View.unknown) Text(l.orderUnknown),
                  for (final (i, line) in counts.lines.indexed) ...[
                    Text(
                      l.localeName == 'sw' ? line.nameSw : line.nameEn,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    if (_view == _View.count)
                      TextField(
                        controller: _inputs[i],
                        maxLength: 17,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                        ),
                        decoration: InputDecoration(
                          labelText: l.countedStock,
                          suffixText: line.unit,
                        ),
                      )
                    else
                      Text(showQuantity(line.expected, line.unit)),
                    const SizedBox(height: 12),
                  ],
                  if (_invalid) Text(l.deliveryMismatch),
                  if (_view == _View.count)
                    FilledButton(onPressed: _review, child: Text(l.reviewStock))
                  else ...[
                    Text(l.orderReceiveReview),
                    FilledButton(
                      onPressed: _send,
                      child: Text(
                        _view == _View.unknown ? l.retryLogin : l.confirmRevoke,
                      ),
                    ),
                    if (_view == _View.review)
                      TextButton(onPressed: _back, child: Text(l.cancelRevoke)),
                  ],
                ],
                if (_view == _View.confirmed || _view == _View.rejected) ...[
                  Text(
                    _view == _View.confirmed
                        ? l.confirmedDelivery
                        : l.deliveryRejected,
                  ),
                  FilledButton(
                    onPressed: widget.onClose,
                    child: Text(l.backStock),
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
