import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/cents.dart';
import '../shell/read_page.dart';
import 'openings.dart';

class OpeningPanel extends StatefulWidget {
  const OpeningPanel({
    super.key,
    required this.shop,
    required this.name,
    required this.load,
    required this.post,
    required this.onBack,
    required this.onDenied,
  });
  final String shop, name;
  final Future<Openings> Function(OpeningQuery) load;
  final Future<void> Function(OpeningWrite) post;
  final VoidCallback onBack;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<OpeningPanel> createState() => _OpeningPanelState();
}

enum _Problem { invalid, conflict, uncertain, offline, failed }

class _OpeningPanelState extends State<OpeningPanel> {
  final _amount = TextEditingController();
  Openings? _page;
  OpeningKind? _kind;
  OpeningWrite? _review;
  _Problem? _problem;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  void _clear() {
    _amount.clear();
    _kind = null;
    _review = null;
    _problem = null;
  }

  bool _denied(Exception e) {
    if (e is AuthFailure && const {401, 403, 404}.contains(e.status)) {
      setState(() {
        _clear();
        _page = null;
      });
      widget.onDenied(e);
      return true;
    }
    return false;
  }

  Future<void> _refresh() async {
    if (_busy) return;
    setState(() {
      _clear();
      _busy = true;
      _page = null;
    });
    try {
      final page = await widget.load(OpeningQuery(widget.shop));
      if (page.shop != widget.shop) throw const AuthFailure();
      if (mounted)
        setState(() {
          _page = page;
          _busy = false;
        });
    } on Exception catch (e) {
      if (!mounted || _denied(e)) return;
      setState(() {
        _busy = false;
        _problem = e is ShopOffline ? _Problem.offline : _Problem.failed;
      });
    }
  }

  void _prepare() {
    if (_busy || _review != null) return;
    FocusScope.of(context).unfocus();
    try {
      final change = _page!.open(_kind!, _amount.text);
      setState(() {
        _review = change;
        _problem = null;
      });
    } on FormatException {
      setState(() => _problem = _Problem.invalid);
    }
  }

  Future<void> _confirm() async {
    final change = _review;
    if (change == null || _busy || _problem == _Problem.conflict) return;
    setState(() => _busy = true);
    try {
      await widget.post(change);
      if (!mounted) return;
      _busy = false;
      await _refresh();
    } on Exception catch (e) {
      if (!mounted || _denied(e)) return;
      setState(() {
        _busy = false;
        _problem = switch (e) {
          AuthFailure(status: 409) => _Problem.conflict,
          AuthFailure(status: 400) when change.cents != null =>
            _Problem.invalid,
          _ => _Problem.uncertain,
        };
        if (_problem == _Problem.invalid) _review = null;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final labels = {
      OpeningKind.cash: l.openingCash,
      OpeningKind.bank: l.openingBank,
      OpeningKind.mpesa: l.openingMpesa,
      OpeningKind.agentFloat: l.openingFloat,
    };
    final page = _page;
    final kind = _kind;
    final review = _review;
    final uncertain = _problem == _Problem.uncertain;
    final conflict = _problem == _Problem.conflict;
    void back() {
      if (kind == null) {
        widget.onBack();
      } else if (conflict || uncertain) {
        _refresh();
      } else {
        setState(_clear);
      }
    }

    String money(BigInt cents) => l.kesAmount(formatStockCents(cents));
    return Scaffold(
      appBar: AppBar(
        title: Text(l.openingTitle, overflow: TextOverflow.ellipsis),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: _busy ? null : back,
          tooltip: MaterialLocalizations.of(context).backButtonTooltip,
        ),
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              key: ValueKey((page, kind, review)),
              padding: const EdgeInsets.all(16),
              children: [
                Text(
                  widget.name,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 16),
                if (_busy) const LinearProgressIndicator(),
                if (page == null) ...[
                  if (!_busy) ...[
                    Text(
                      _problem == _Problem.offline
                          ? l.shopOffline
                          : l.openingError,
                    ),
                    FilledButton(
                      onPressed: _refresh,
                      child: Text(l.retryLogin),
                    ),
                  ],
                ] else if (kind == null) ...[
                  Text(l.openingHelp),
                  const SizedBox(height: 12),
                  for (final entry in labels.entries)
                    Card(
                      child: ListTile(
                        title: Text(entry.value),
                        subtitle: Text(
                          page.amount(entry.key) == null
                              ? l.openingEmpty
                              : money(page.amount(entry.key)!),
                        ),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => setState(() {
                          _kind = entry.key;
                          if (page.amount(entry.key) != null)
                            _review = page.reverse(entry.key);
                        }),
                      ),
                    ),
                  TextButton(
                    onPressed: _refresh,
                    child: Text(l.openingRefresh),
                  ),
                ] else ...[
                  Text(
                    labels[kind]!,
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 12),
                  if (review == null) ...[
                    TextField(
                      controller: _amount,
                      decoration: InputDecoration(labelText: l.openingAmount),
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                        signed: true,
                      ),
                      onSubmitted: (_) => _prepare(),
                    ),
                    if (_problem == _Problem.invalid) Text(l.openingInvalid),
                    const SizedBox(height: 12),
                    FilledButton(
                      onPressed: _prepare,
                      child: Text(l.reviewStock),
                    ),
                  ] else ...[
                    Text(
                      review.cents == null ? l.openingUndo : l.openingReview,
                    ),
                    const SizedBox(height: 12),
                    Text(
                      money(review.cents ?? page.amount(kind)!),
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 16),
                    if (uncertain) Text(l.openingUncertain),
                    if (conflict)
                      Text(l.openingConflict)
                    else
                      FilledButton(
                        onPressed: _busy ? null : _confirm,
                        child: Text(uncertain ? l.retryLogin : l.confirmRevoke),
                      ),
                  ],
                  TextButton(
                    onPressed: _busy ? null : back,
                    child: Text(
                      conflict || uncertain ? l.openingRefresh : l.cancelRevoke,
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
