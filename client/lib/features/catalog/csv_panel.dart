import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/format.dart';
import 'csv_draft.dart';
import 'product_import.dart';

class CsvPanel extends StatefulWidget {
  const CsvPanel({
    super.key,
    required this.name,
    required this.draft,
    required this.onBack,
    required this.onSaved,
    required this.onDenied,
  });
  final String name;
  final CsvDraft draft;
  final VoidCallback onBack, onSaved;
  final ValueChanged<AuthFailure> onDenied;

  @override
  State<CsvPanel> createState() => _CsvPanelState();
}

class _CsvPanelState extends State<CsvPanel> {
  @override
  void initState() {
    super.initState();
    widget.draft.addListener(_changed);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _changed();
    });
  }

  @override
  void dispose() {
    widget.draft.removeListener(_changed);
    super.dispose();
  }

  void _changed() {
    final draft = widget.draft;
    final denied = draft.denied;
    if (denied != null) {
      widget.onDenied(denied);
    } else if (draft.saved) {
      widget.onSaved();
    } else {
      setState(() {});
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final d = widget.draft;
    final preview = d.preview;
    final problem = d.problem;
    return Scaffold(
      appBar: AppBar(
        title: Text(l.importCsv),
        automaticallyImplyLeading: false,
      ),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: Column(
              children: [
                Expanded(
                  child: ListView(
                    key: ValueKey(preview),
                    padding: const EdgeInsets.all(16),
                    children: [
                      Text(
                        widget.name,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 12),
                      if (preview == null) ...[
                        Text(l.csvLimits),
                        const SizedBox(height: 12),
                        Text(l.csvHeader),
                        SelectableText(l.csvColumns),
                        const SizedBox(height: 12),
                        Text(d.selected ? l.csvSelected : l.csvUnlock),
                      ] else ...[
                        Text(preview.canConfirm ? l.csvReview : l.csvErrors),
                        for (final row in preview.rows) _Line(row),
                      ],
                    ],
                  ),
                ),
                if (problem != null)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    child: Semantics(
                      liveRegion: true,
                      child: Text(
                        switch (problem) {
                          CsvProblem.invalid => l.csvInvalid,
                          CsvProblem.oversized => l.csvTooLarge,
                          CsvProblem.conflict => l.productConflict,
                          CsvProblem.uncertain => l.productUnconfirmed,
                          CsvProblem.throttled => l.csvThrottle,
                          CsvProblem.preview => l.csvUnavailable,
                        },
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  ),
                if (d.busy)
                  const LinearProgressIndicator()
                else
                  Wrap(
                    alignment: WrapAlignment.center,
                    spacing: 8,
                    children: [
                      TextButton(
                        onPressed: widget.onBack,
                        child: Text(
                          d.attempted ? l.reloadCatalog : l.cancelRevoke,
                        ),
                      ),
                      if (!d.attempted)
                        OutlinedButton(
                          onPressed: d.select,
                          child: Text(l.chooseCsv),
                        ),
                      if (problem != CsvProblem.conflict &&
                          (d.selected || preview?.canConfirm == true))
                        FilledButton(
                          onPressed: d.submit,
                          child: Text(
                            d.attempted
                                ? l.retryLogin
                                : preview == null
                                ? l.previewCsv
                                : l.confirmRevoke,
                          ),
                        ),
                    ],
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Line extends StatelessWidget {
  const _Line(this.row);
  final ImportRow row;
  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final data = row.fields;
    final issue = row.error;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l.csvLine(row.line),
              style: Theme.of(context).textTheme.labelLarge,
            ),
            if (issue != null)
              Text(switch (issue) {
                RowIssue.columns => l.csvBadColumns,
                RowIssue.invalid_product => l.csvBadLabel,
                RowIssue.barcode_taken => l.csvTaken,
                RowIssue.duplicate_barcode => l.csvDuplicate,
                RowIssue.sell_price_kes => l.csvBadPrice,
                RowIssue.reorder_level => l.csvBadLevel,
              }, style: TextStyle(color: Theme.of(context).colorScheme.error))
            else if (data != null) ...[
              Text('${data["name_en"]} · ${data["name_sw"]}'),
              Text(
                '${ShopFormat.of(context).kes(int.parse(data["sell_price_cents"]!))} / ${data["unit"]}',
              ),
              if (data["barcode"]!.isNotEmpty)
                Text('${l.barcode} · ${data["barcode"]}'),
              Text(
                '${l.reorderLevel} · ${_quantity(data["reorder_thousandths"]!)}',
              ),
            ],
          ],
        ),
      ),
    );
  }

  String _quantity(String digits) {
    final v = digits.padLeft(4, '0');
    final i = v.length - 3;
    return '${v.substring(0, i)}.${v.substring(i)}';
  }
}
