import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../purchases/quantity.dart';
import '../shell/cents.dart';
import '../shell/format.dart';
import 'receipt.dart';
import 'sale_values.dart';

/// Receipt lookup is independent of the completed POST. Retry only the read.
class ReceiptView extends StatefulWidget {
  const ReceiptView({
    super.key,
    required this.shop,
    required this.sale,
    required this.load,
    required this.onDenied,
    this.onReturn,
  });
  final void Function(SaleReceipt, ReceiptLine)? onReturn;
  final String shop;
  final SaleRequest sale;
  final Future<SaleReceipt> Function(ReceiptQuery) load;
  final ValueChanged<AuthFailure> onDenied;
  @override
  State<ReceiptView> createState() => _ReceiptState();
}

class _ReceiptState extends State<ReceiptView> {
  SaleReceipt? _data;
  bool _busy = false;
  bool _failed = false;

  Future<void> _read() async {
    if (_busy) return;
    final sale = widget.sale;
    setState(() {
      _busy = true;
      _failed = false;
    });
    try {
      final data = await widget.load(ReceiptQuery(widget.shop, sale.id));
      if (!mounted) return;
      if (data.source.shop != widget.shop ||
          data.source.id != sale.id ||
          data.cash != sale.cashCents ||
          data.mpesa != sale.mpesaCents)
        throw const AuthFailure();
      setState(() => _data = data);
    } on Exception catch (e) {
      if (!mounted) return;
      if (e is AuthFailure && const {401, 403, 404}.contains(e.status)) {
        widget.onDenied(e);
        return;
      }
      setState(() => _failed = true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final data = _data;
    if (_busy) return const LinearProgressIndicator();
    if (data == null)
      return Column(
        children: [
          if (_failed) Text(l.receiptError),
          OutlinedButton(onPressed: _read, child: Text(l.viewReceipt)),
        ],
      );
    final lines = data.lines;
    String money(BigInt value) => l.kesAmount(formatStockCents(value));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(ShopFormat.of(context).timestamp(data.soldAt)),
        if (lines == null)
          Text(l.receiptMissing)
        else if (lines.isEmpty)
          Text(l.saleHelp)
        else
          for (final row in lines)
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
                    Text(
                      '${showQuantity(row.thousandths, row.unit)} × ${money(row.price)}',
                    ),
                    if (row.discount > BigInt.zero)
                      Text('${l.saleDiscount} · ${money(row.discount)}'),
                    Text(money(row.revenue)),
                    if (widget.onReturn != null)
                      OutlinedButton(
                        onPressed: () => widget.onReturn?.call(data, row),
                        child: Text(l.returnItem),
                      ),
                  ],
                ),
              ),
            ),
      ],
    );
  }
}
