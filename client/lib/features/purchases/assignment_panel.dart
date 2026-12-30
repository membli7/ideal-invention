import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'assignment.dart';
import 'order.dart';

class AssignmentPanel extends StatefulWidget {
  const AssignmentPanel({
    super.key,
    required this.purchase,
    required this.directory,
    required this.onDenied,
    required this.onCancel,
    required this.onClose,
  });
  final OrderRequest purchase;
  final AssignmentDirectory directory;
  final ValueChanged<AuthFailure> onDenied;
  final VoidCallback onCancel, onClose;

  @override
  State<AssignmentPanel> createState() => _AssignmentPanelState();
}

enum _Stage { loading, list, failed, review, sending, unknown, rejected, saved }

class _AssignmentPanelState extends State<AssignmentPanel> {
  _Stage _stage = _Stage.loading;
  String? _cursor;
  RecipientPage? _page;
  Recipient? _recipient;
  Assignment? _pending;
  bool _offline = false;

  @override
  void initState() {
    super.initState();
    _load(null);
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
        _stage = _Stage.failed;
      } else if (error is AuthFailure &&
          const {400, 409, 413}.contains(error.status)) {
        _stage = _Stage.rejected;
      } else {
        _stage = _Stage.unknown;
      }
    });
  }

  Future<void> _load(String? cursor) async {
    setState(() {
      _stage = _Stage.loading;
      _cursor = cursor;
      _page = null;
      _recipient = null;
      _pending = null;
    });
    try {
      final page = await widget.directory.load(
        RecipientQuery(widget.purchase.shopId, cursor: cursor),
      );
      if (!mounted) return;
      setState(() {
        _page = page;
        _stage = _Stage.list;
      });
    } on Exception catch (error) {
      _fail(error);
    }
  }

  void _review(Recipient recipient) {
    if (_stage != _Stage.list) return;
    final pending = Assignment(widget.purchase, recipient);
    setState(() {
      _recipient = recipient;
      _pending = pending;
      _page = null;
      _stage = _Stage.review;
    });
  }

  Future<void> _send() async {
    if (_stage != _Stage.review && _stage != _Stage.unknown) return;
    setState(() => _stage = _Stage.sending);
    try {
      await widget.directory.assign(_pending!);
      if (mounted) setState(() => _stage = _Stage.saved);
    } on Exception catch (error) {
      _fail(error, write: true);
    }
  }

  void _back() {
    switch (_stage) {
      case _Stage.review:
        _load(_cursor);
      case _Stage.list || _Stage.failed:
        widget.onCancel();
      default:
        widget.onClose();
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final page = _page;
    final busy = _stage == _Stage.loading || _stage == _Stage.sending;
    return Scaffold(
      appBar: AppBar(
        title: Text(
          _stage == _Stage.saved ? l.assignedTitle : l.assignDelivery,
        ),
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
              key: ValueKey((_stage, _cursor)),
              padding: const EdgeInsets.all(16),
              children: [
                if (busy) const LinearProgressIndicator(),
                if (_stage == _Stage.failed) ...[
                  Text(_offline ? l.shopOffline : l.assignFailed),
                  FilledButton(
                    onPressed: () => _load(_cursor),
                    child: Text(l.retryLogin),
                  ),
                ],
                if (_stage == _Stage.list && page != null) ...[
                  Text(page.items.isEmpty ? l.assignEmpty : l.assignHelp),
                  for (final person in page.items)
                    Card(
                      child: ListTile(
                        title: Text(person.userId),
                        onTap: () => _review(person),
                      ),
                    ),
                  if (page.next != null)
                    FilledButton(
                      onPressed: () => _load(page.next),
                      child: Text(l.nextShops),
                    ),
                  if (_cursor != null)
                    TextButton(
                      onPressed: () => _load(null),
                      child: Text(l.firstShops),
                    ),
                ],
                if (_stage == _Stage.review || _stage == _Stage.unknown) ...[
                  Text(l.assignReview),
                  const SizedBox(height: 12),
                  Text(
                    _recipient!.userId,
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 12),
                  if (_stage == _Stage.unknown) Text(l.orderUnknown),
                  FilledButton(
                    onPressed: _send,
                    child: Text(
                      _stage == _Stage.unknown ? l.retryLogin : l.confirmRevoke,
                    ),
                  ),
                  if (_stage == _Stage.review)
                    TextButton(onPressed: _back, child: Text(l.cancelRevoke)),
                ],
                if (_stage == _Stage.saved || _stage == _Stage.rejected) ...[
                  if (_stage == _Stage.saved) ...[
                    Text(l.assignSaved),
                    SelectableText(_pending!.id),
                  ] else
                    Text(l.assignConflict),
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
