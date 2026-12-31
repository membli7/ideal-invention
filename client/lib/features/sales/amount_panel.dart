import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/cents.dart';
import 'amount_sale.dart';

class AmountPanel extends StatefulWidget {
  const AmountPanel({
    super.key,
    required this.shop,
    required this.name,
    required this.post,
    required this.onBack,
    required this.onDenied,
  });
  final String shop, name;
  final Future<void> Function(AmountSale) post;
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
  AmountSale? _sale;

  @override
  void dispose() {
    _amount.dispose();
    _cash.dispose();
    super.dispose();
  }

  void _reset() {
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
      _sale ??= switch (_tender) {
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
      await widget.post(_sale!);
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
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label),
  );

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final sale = _sale;
    final labels = {
      _Tender.cash: l.openingCash,
      _Tender.mpesa: l.openingMpesa,
      _Tender.split: l.saleSplit,
    };
    String money(BigInt cents) => l.kesAmount(formatStockCents(cents));
    return Scaffold(
      appBar: AppBar(
        title: Text(l.saleTitle, overflow: TextOverflow.ellipsis),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
          onPressed: _stage == _Stage.sending || _stage == _Stage.uncertain
              ? null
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
                if (sale == null) ...[
                  _field(_amount, l.saleAmount),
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
                      l.saleInvalid,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  const SizedBox(height: 12),
                  FilledButton(onPressed: _save, child: Text(l.saleRecord)),
                  const SizedBox(height: 12),
                  Text(l.saleHelp),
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
                  Text(sale.id),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
