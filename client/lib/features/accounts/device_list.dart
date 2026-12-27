import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import 'session_device.dart';

class DeviceList extends StatefulWidget {
  const DeviceList({
    super.key,
    required this.devices,
    required this.onLogout,
    required this.onRefresh,
    required this.onRevoke,
    this.warning,
  });
  final List<SessionDevice> devices;
  final VoidCallback onRefresh;
  final VoidCallback onLogout;
  final ValueChanged<SessionDevice> onRevoke;
  final String? warning;
  @override
  State<DeviceList> createState() => _DeviceListState();
}

class _DeviceListState extends State<DeviceList> {
  SessionDevice? _confirm;
  String _time(BuildContext context, DateTime utc) {
    // Active sessions are recent. Nairobi observes UTC+03:00 year round.
    final time = utc.add(const Duration(hours: 3));
    final day = MaterialLocalizations.of(context).formatMediumDate(time);
    final hour = time.hour.toString().padLeft(2, '0');
    final minute = time.minute.toString().padLeft(2, '0');
    final second = time.second.toString().padLeft(2, '0');
    return '$day · $hour:$minute:$second';
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context)!;
    final theme = Theme.of(context);
    final current = widget.devices.singleWhere((d) => d.current);
    return Scaffold(
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        l.yourDevices,
                        style: theme.textTheme.headlineSmall,
                      ),
                    ),
                    IconButton(
                      onPressed: widget.onRefresh,
                      tooltip: l.reloadDevices,
                      icon: const Icon(Icons.refresh),
                    ),
                  ],
                ),
                Text(l.nairobiLogins, style: theme.textTheme.bodyMedium),
                if (widget.warning != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      widget.warning!,
                      style: TextStyle(color: theme.colorScheme.error),
                    ),
                  ),
                for (final device in [
                  current,
                  ...widget.devices.where((d) => !d.current),
                ])
                  Card(
                    margin: const EdgeInsets.only(top: 8),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 12,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            device.current ? l.currentBrowser : l.otherDevice,
                            style: theme.textTheme.titleMedium,
                          ),
                          Text(_time(context, device.createdAt)),
                          const SizedBox(height: 8),
                          if (device.current)
                            FilledButton(
                              onPressed: widget.onLogout,
                              child: Text(l.signOut),
                            )
                          else if (_confirm == device) ...[
                            Text(l.revokePrompt),
                            Wrap(
                              children: [
                                TextButton(
                                  onPressed: () =>
                                      setState(() => _confirm = null),
                                  child: Text(l.cancelRevoke),
                                ),
                                FilledButton(
                                  onPressed: () => widget.onRevoke(device),
                                  child: Text(l.confirmRevoke),
                                ),
                              ],
                            ),
                          ] else
                            OutlinedButton(
                              onPressed: () =>
                                  setState(() => _confirm = device),
                              child: Text(l.revokeAccess),
                            ),
                        ],
                      ),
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
