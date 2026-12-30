import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/cents.dart';
import '../shell/format.dart';
import '../shell/read_page.dart';
import 'order.dart';

class HistoryPanel extends StatefulWidget {
  const HistoryPanel({
    super.key,
    required this.shop,
    required this.load,
    required this.onOpen,
    required this.onDenied,
    required this.onClose,
  });
  final String shop;
  final Future<HistoryPage> Function(HistoryQuery) load;
  final ValueChanged<PastPurchase> onOpen;
  final ValueChanged<AuthFailure> onDenied;
  final VoidCallback onClose;

  @override
  State<HistoryPanel> createState() => _HistoryPanelState();
}

class _HistoryPanelState extends State<HistoryPanel> {
  HistoryPage? _page;
  String? _cursor;
  bool _busy = false;
  bool _offline = false;

  @override
  void initState() {
    super.initState();
    _load(null);
  }

  Future<void> _load(String? cursor) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _cursor = cursor;
      _page = null;
      _offline = false;
    });
    try {
      final page = await widget.load(HistoryQuery(widget.shop, cursor: cursor));
      if (!mounted) return;
      setState(() {
        _page = page;
        _busy = false;
      });
    } on Exception catch (error) {
      if (!mounted) return;
      if (error is AuthFailure &&
          const {401, 403, 404}.contains(error.status)) {
        widget.onDenied(error);
        return;
      }
      setState(() {
        _offline = error is ShopOffline;
        _busy = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final fmt = ShopFormat.of(context);
    final page = _page;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.purchaseHistory),
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: widget.onClose,
          icon: const Icon(Icons.arrow_back),
        ),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey(_cursor),
              padding: const EdgeInsets.all(16),
              children: [
                if (_busy)
                  const LinearProgressIndicator()
                else if (page == null) ...[
                  Text(_offline ? l.shopOffline : l.historyError),
                  FilledButton(
                    onPressed: () => _load(_cursor),
                    child: Text(l.retryLogin),
                  ),
                ] else ...[
                  if (page.orders.isEmpty) Text(l.noHistory),
                  for (final order in page.orders)
                    Card(
                      child: ListTile(
                        title: Text(order.id),
                        subtitle: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(fmt.timestamp(order.createdAt)),
                            if (order.supplier != null) Text(order.supplier!),
                            Text(
                              l.localeName == 'sw'
                                  ? order.lines.first.nameSw
                                  : order.lines.first.nameEn,
                            ),
                            Text(
                              l.kesAmount(
                                formatStockCents(order.latest.totalCents),
                              ),
                            ),
                            Text(switch (order.latest.action) {
                              OrderAction.purchase =>
                                order.latest.assignmentId == null
                                    ? l.orderSaved
                                    : l.historyAssigned,
                              OrderAction.receive => l.orderReceived,
                              OrderAction.reverse => l.orderReversed,
                            }),
                          ],
                        ),
                        onTap: () => widget.onOpen(order),
                      ),
                    ),
                  if (page.next != null)
                    FilledButton(
                      onPressed: () => _load(page.next),
                      child: Text(l.nextShops),
                    ),
                ],
                if (!_busy && (page != null || _cursor != null))
                  TextButton(
                    onPressed: () => _load(null),
                    child: Text(
                      _cursor == null ? l.historyRefresh : l.firstShops,
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
