import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../purchases/quantity.dart';
import '../shell/cents.dart';
import 'item_return.dart';
import 'receipt.dart';

class ReturnPanel extends StatefulWidget {
  const ReturnPanel({
    super.key,
    required this.receipt,
    required this.line,
    required this.post,
    required this.onBack,
    required this.onNew,
    required this.onDenied,
  });
  final SaleReceipt receipt;
  final ReceiptLine line;
  final Future<void> Function(ItemReturn) post;
  final VoidCallback onBack, onNew;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<ReturnPanel> createState() => _ReturnState();
}

enum _Stage { editing, invalid, sending, uncertain, conflict, saved }

class _ReturnState extends State<ReturnPanel> {
  final _quantity = TextEditingController();
  final _cash = TextEditingController();
  final _mpesa = TextEditingController();
  Disposition? _choice;
  ItemReturn? _pending;
  _Stage _stage = _Stage.editing;

  @override
  void dispose() {
    _quantity.dispose();
    _cash.dispose();
    _mpesa.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final retry = _stage == _Stage.uncertain;
    if (!retry && _stage != _Stage.invalid && _stage != _Stage.editing) return;
    FocusScope.of(context).unfocus();
    try {
      final kind = _choice;
      if (kind == null) throw const FormatException();
      _pending ??= ItemReturn(
        widget.receipt,
        widget.line,
        kind,
        quantity: _quantity.text,
        cash: _cash.text,
        mpesa: _mpesa.text,
      );
    } on FormatException {
      setState(() => _stage = _Stage.invalid);
      return;
    }
    setState(() => _stage = _Stage.sending);
    try {
      await widget.post(_pending!);
      if (mounted) setState(() => _stage = _Stage.saved);
    } on Exception catch (error) {
      if (!mounted) return;
      if (error is AuthFailure) {
        if (const {401, 403, 404}.contains(error.status)) {
          widget.onDenied(error);
          return;
        }
        // A rejected retry cannot rule out an earlier accepted request.
        if (!retry && const {400, 413, 415}.contains(error.status)) {
          setState(() {
            _pending = null;
            _stage = _Stage.invalid;
          });
          return;
        }
      }
      setState(
        () => _stage = error is AuthFailure && error.status == 409
            ? _Stage.conflict
            : _Stage.uncertain,
      );
    }
  }

  Widget _field(TextEditingController controller, String label) => TextField(
    controller: controller,
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label),
  );

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final line = widget.line;
    final pending = _pending;
    final blocked = _stage == _Stage.uncertain || _stage == _Stage.sending;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.returnItem, overflow: TextOverflow.ellipsis),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: blocked ? null : widget.onBack,
        ),
      ),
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
                  Text(
                    l.localeName == 'sw' ? line.nameSw : line.nameEn,
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  Text(
                    '${showQuantity(pending?.thousandths ?? line.thousandths, line.unit)} · ${l.kesAmount(formatStockCents(pending?.refundCents ?? line.revenue))}',
                  ),
                  const SizedBox(height: 12),
                  if (pending == null) ...[
                    Text(l.returnHelp),
                    _field(_quantity, '${l.purchaseQuantity} (${line.unit})'),
                    _field(_cash, l.returnCash),
                    _field(_mpesa, l.returnMpesa),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      children: [
                        for (final choice in Disposition.values)
                          ChoiceChip(
                            label: Text(
                              choice == Disposition.resalable
                                  ? l.returnStock
                                  : l.returnDiscard,
                            ),
                            selected: _choice == choice,
                            onSelected: (_) => setState(() => _choice = choice),
                          ),
                      ],
                    ),
                    if (_stage == _Stage.invalid)
                      Text(
                        l.returnInvalid,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    const SizedBox(height: 12),
                    FilledButton(
                      onPressed: _submit,
                      child: Text(l.returnRecord),
                    ),
                  ] else ...[
                    Text(
                      _choice == Disposition.resalable
                          ? l.returnStock
                          : l.returnDiscard,
                    ),
                    if (_stage == _Stage.sending)
                      const LinearProgressIndicator(),
                    if (_stage == _Stage.uncertain) ...[
                      Text(l.orderUnknown),
                      FilledButton(
                        onPressed: _submit,
                        child: Text(l.retryLogin),
                      ),
                    ],
                    if (_stage == _Stage.conflict) Text(l.returnConflict),
                    if (_stage == _Stage.saved) ...[
                      Text(l.returnSaved),
                      FilledButton(
                        onPressed: widget.onNew,
                        child: Text(l.saleNext),
                      ),
                    ],
                    Text(pending.id),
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
