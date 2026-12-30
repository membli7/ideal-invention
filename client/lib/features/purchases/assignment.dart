import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../accounts/login_challenge.dart';
import '../shell/read_page.dart';
import 'order.dart';

final _id = RegExp(
  r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
);
final _cursor = RegExp(r'^[!-~]{1,512}$');

final class Recipient {
  const Recipient._(this._shop, this._membership, this.userId);
  final String _shop, _membership, userId;
}

final class RecipientPage {
  const RecipientPage._(this.items, this.next);
  final List<Recipient> items;
  final String? next;
}

final class RecipientQuery {
  const RecipientQuery(this.shop, {this.cursor});
  final String shop;
  final String? cursor;

  Future<RecipientPage> read(
    http.Client client,
    Uri origin, {
    String? access,
  }) async {
    if (!_id.hasMatch(shop)) throw const AuthFailure();
    return readPage(
      client,
      origin,
      path: '/shops/$shop/memberships',
      cursor: cursor,
      access: access,
      limit: 32768,
      decode: (bytes, previous, headers) {
        final Object? page = jsonDecode(utf8.decode(bytes));
        if (page case {'memberships': List<Object?> rows, 'next': String? next}
            when page.length == 2 && rows.length <= 50) {
          if (next != null &&
              (next == previous || rows.isEmpty || !_cursor.hasMatch(next)))
            throw const AuthFailure();
          final recipients = <Recipient>[];
          final members = <String>{};
          final users = <String>{};
          for (final row in rows) {
            if (row
                case {
                  'id': String id,
                  'user_id': String user,
                  'role': String role,
                  'active': bool active,
                }
                when row.length == 4 &&
                    _id.hasMatch(id) &&
                    _id.hasMatch(user) &&
                    const {'owner', 'attendant'}.contains(role) &&
                    members.add(id) &&
                    users.add(user)) {
              if (role == 'attendant' && active)
                recipients.add(Recipient._(shop, id, user));
            } else {
              throw const AuthFailure();
            }
          }
          return RecipientPage._(List.unmodifiable(recipients), next);
        }
        throw const AuthFailure();
      },
    );
  }
}

final class Assignment {
  Assignment(OrderRecord purchase, Recipient recipient)
    : path = '/shops/${purchase.shopId}/delivery-assignments' {
    if (purchase.action != OrderAction.purchase ||
        purchase.assignmentId != null ||
        recipient._shop != purchase.shopId)
      throw const FormatException();
    data = Map.unmodifiable({
      'request_id': id,
      'purchase_id': purchase.id,
      'recipient_id': recipient._membership,
    });
  }
  final String path;
  final id = const Uuid().v4();
  late final Map<String, String> data;
}

final class AssignmentDirectory {
  const AssignmentDirectory(this.load, this.assign);
  final Future<RecipientPage> Function(RecipientQuery) load;
  final Future<void> Function(Assignment) assign;
}
