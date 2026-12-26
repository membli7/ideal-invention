import 'dart:convert';

import 'login_challenge.dart';

/// Devices belong to an account. A valid list alone grants no shop rights.
final class SessionDevice {
  const SessionDevice._(this.id, this.createdAt, this.current);
  final String id;
  final DateTime createdAt;
  final bool current;
  static final _uuid = RegExp(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
  );
  static final _utc = RegExp(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$');

  static SessionDevice _parse(Object? value) {
    if (value
        case {
          'id': String id,
          'current': bool current,
          'created_at': String timestamp,
        }
        when value.length == 3 &&
            _uuid.hasMatch(id) &&
            _utc.hasMatch(timestamp)) {
      final instant = DateTime.tryParse(timestamp);
      // DateTime.parse silently normalizes impossible calendar values.
      final canonical = timestamp.length == 20
          ? timestamp.replaceFirst('Z', '.000Z')
          : timestamp;
      if (instant != null && instant.toIso8601String() == canonical) {
        return SessionDevice._(id, instant, current);
      }
    }
    throw const AuthFailure();
  }

  static List<SessionDevice> decode(List<int> bytes) {
    final Object? data = jsonDecode(utf8.decode(bytes));
    if (data case {'devices': List<Object?> rows} when data.length == 1) {
      final result = rows.map(_parse).toList();
      if (result.where((d) => d.current).length == 1 &&
          result.map((d) => d.id).toSet().length == result.length) {
        return List.unmodifiable(result);
      }
    }
    throw const AuthFailure();
  }
}
