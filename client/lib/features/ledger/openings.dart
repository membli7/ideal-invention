import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';

enum OpeningKind {
  cash('cash'),
  mpesa('mpesa'),
  bank('bank'),
  agentFloat('agent_float');

  const OpeningKind(this.wire);
  final String wire;
}

final _uuid = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
);
final _integer = RegExp(r'^-?[1-9][0-9]{0,18}$');
final _kes = RegExp(r'^(-?)(0|[1-9][0-9]{0,16})(?:\.([0-9]{1,2}))?$');
final _max = BigInt.parse('9223372036854775807');

final class OpeningQuery {
  OpeningQuery(this.shop) {
    if (!_uuid.hasMatch(shop)) throw ArgumentError();
  }
  final String shop;

  Future<Openings> read(http.Client client, Uri origin, {String? access}) =>
      readPage(
        client,
        origin,
        path: '/shops/$shop/opening-balances',
        cursor: null,
        access: access,
        limit: 2048,
        decode: (bytes, _, _) =>
            Openings._decode(shop, jsonDecode(utf8.decode(bytes))),
      );
}

typedef _Head = ({String id, BigInt? cents});

final class Openings {
  Openings._(this.shop, this._heads);
  final String shop;
  final Map<OpeningKind, _Head> _heads;

  static Openings _decode(String shop, Object? data) {
    if (data case {'openings': List<Object?> rows}
        when data.length == 1 && rows.length <= OpeningKind.values.length) {
      final ids = <String>{};
      final heads = <OpeningKind, _Head>{};
      for (final row in rows) {
        if (row
            case {
              'id': String id,
              'kind': String name,
              'reversed': bool reversed,
              'cents': String? raw,
            }
            when row.length == 4 &&
                _uuid.hasMatch(id) &&
                ids.add(id) &&
                reversed == (raw == null)) {
          final kind = OpeningKind.values.firstWhere(
            (k) => k.wire == name,
            orElse: () => throw const AuthFailure(),
          );
          if (heads.containsKey(kind) ||
              (raw != null && !_integer.hasMatch(raw)))
            throw const AuthFailure();
          final cents = raw == null ? null : BigInt.parse(raw);
          if (cents != null && cents.abs() > _max) throw const AuthFailure();
          heads[kind] = (id: id, cents: cents);
        } else {
          throw const AuthFailure();
        }
      }
      return Openings._(shop, Map.unmodifiable(heads));
    }
    throw const AuthFailure();
  }

  BigInt? amount(OpeningKind kind) => _heads[kind]?.cents;

  OpeningWrite open(OpeningKind kind, String input) {
    final head = _heads[kind];
    if (head?.cents != null) throw StateError('Active opening');
    final match = _kes.firstMatch(input);
    if (match == null) throw const FormatException();
    final amount = BigInt.parse(
      match[1]! + match[2]! + (match[3] ?? '').padRight(2, '0'),
    );
    if (amount == BigInt.zero || amount.abs() > _max)
      throw const FormatException();
    return OpeningWrite._('/shops/$shop/opening-balances', kind, amount, {
      'kind': kind.wire,
      'cents': amount.toString(),
      'after_reversal': head?.id ?? '',
    });
  }

  OpeningWrite reverse(OpeningKind kind) {
    final head = _heads[kind];
    if (head == null || head.cents == null) throw StateError('Missing opening');
    return OpeningWrite._('/shops/$shop/opening-reversals', kind, null, {
      'opening_id': head.id,
    });
  }
}

/// Capture the key and predecessor once, before the owner confirms.
final class OpeningWrite {
  OpeningWrite._(this.path, this.kind, this.cents, Map<String, String> fields) {
    data = Map.unmodifiable({...fields, 'request_id': id});
  }
  final String path;
  final OpeningKind kind;
  final BigInt? cents;
  final String id = const Uuid().v4();
  late final Map<String, String> data;
}
