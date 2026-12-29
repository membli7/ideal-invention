import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import 'adjustment.dart';
import 'quantity.dart';
import 'stock_page.dart';

class AdjustmentPanel extends StatefulWidget {
  const AdjustmentPanel({
    super.key,
    required this.item,
    required this.write,
    required this.onClose,
    required this.onDenied,
  });

  final StockItem item;
  final Future<void> Function(Adjustment) write;
  final ValueChanged<bool> onClose;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<AdjustmentPanel> createState() => _AdjustmentPanelState();
}

enum _Problem { invalid, conflict, uncertain }

class _AdjustmentPanelState extends State<AdjustmentPanel> {
  final _amount = TextEditingController();
  AdjustmentReason? _reason;
  Adjustment? _review;
  _Problem? _problem;
  bool _busy = false;

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  void _prepare() {
    final reason = _reason;
    if (reason == null || _review != null) return;
    FocusScope.of(context).unfocus();
    try {
      final write = Adjustment(widget.item, reason, _amount.text);
      setState(() {
        _review = write;
        _problem = null;
      });
    } on FormatException {
      setState(() => _problem = _Problem.invalid);
    }
  }

  Future<void> _submit() async {
    final change = _review;
    if (change == null || _busy || _problem == _Problem.conflict) return;
    setState(() => _busy = true);
    try {
      await widget.write(change);
      if (mounted) widget.onClose(true);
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
        if (_problem == _Problem.invalid) _review = null;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final item = widget.item;
    final review = _review;
    final reason = _reason;
    final reload =
        _problem == _Problem.conflict || _problem == _Problem.uncertain;
    final labels = {
      AdjustmentReason.count: l.adjustCount,
      AdjustmentReason.damage: l.adjustDamage,
      AdjustmentReason.expiry: l.adjustExpiry,
      AdjustmentReason.theft: l.adjustTheft,
    };
    final amountLabel = reason == AdjustmentReason.count
        ? l.countedStock
        : l.stockLoss;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          icon: const Icon(Icons.arrow_back),
          onPressed: _busy ? null : () => widget.onClose(reload),
        ),
        title: Text(l.adjustStock),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey(review),
              padding: const EdgeInsets.all(16),
              children: [
                Text(
                  l.localeName == 'sw' ? item.nameSw : item.nameEn,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 12),
                Text(l.stockBefore),
                Text(showQuantity(item.quantityThousandths, item.unit)),
                const SizedBox(height: 16),
                if (review == null) ...[
                  Text(l.adjustReason),
                  Wrap(
                    spacing: 8,
                    children: [
                      for (final option in labels.entries)
                        ChoiceChip(
                          label: Text(option.value),
                          selected: reason == option.key,
                          onSelected: (_) => setState(() {
                            if (reason != option.key) _amount.clear();
                            _reason = option.key;
                            _problem = null;
                          }),
                        ),
                    ],
                  ),
                  if (reason != null) ...[
                    const SizedBox(height: 16),
                    TextField(
                      controller: _amount,
                      decoration: InputDecoration(
                        labelText: amountLabel,
                        suffixText: item.unit,
                      ),
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      onSubmitted: (_) => _prepare(),
                    ),
                    if (_problem == _Problem.invalid) Text(l.stockFormat),
                    const SizedBox(height: 16),
                    FilledButton(
                      onPressed: _prepare,
                      child: Text(l.reviewStock),
                    ),
                  ],
                ] else ...[
                  Text(labels[reason]!),
                  Text(amountLabel),
                  Text('${_amount.text} ${item.unit}'),
                  const SizedBox(height: 12),
                  Text(l.stockAfter),
                  Text(
                    showQuantity(review.after, item.unit),
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  if (review.after < 0) Text(l.negativeStock),
                  if (review.after > 0 &&
                      review.after > item.quantityThousandths)
                    Text(l.stockGain),
                  const SizedBox(height: 16),
                  if (_busy) const LinearProgressIndicator(),
                  if (_problem == _Problem.conflict) Text(l.stockConflict),
                  if (_problem == _Problem.uncertain) Text(l.stockUncertain),
                  if (_problem != _Problem.conflict)
                    FilledButton(
                      onPressed: _busy ? null : _submit,
                      child: Text(reload ? l.retryLogin : l.confirmRevoke),
                    ),
                ],
                TextButton(
                  onPressed: _busy ? null : () => widget.onClose(reload),
                  child: Text(reload ? l.refreshStock : l.cancelRevoke),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
