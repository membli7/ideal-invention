import 'dart:convert';

import '../accounts/login_challenge.dart';

/// Success requires a matching acknowledgement, even after a retry.
void confirmCreation(String id, List<int> bytes) {
  if (bytes.length > 1024) throw const AuthFailure();
  try {
    final Object? value = jsonDecode(utf8.decode(bytes));
    if (value case {'id': String key} when value.length == 1 && key == id)
      return;
  } on FormatException {
    throw const AuthFailure();
  }
  throw const AuthFailure();
}
