import 'package:uuid/uuid.dart';

/// Reuse this object for a send retry. Generate a fresh one for a resend.
final class LoginChallenge {
  LoginChallenge(this._phone) {
    if (_phone.length > 24 ||
        !RegExp(r'^\+?[0-9]+(?:[ -][0-9]+)*$').hasMatch(_phone) ||
        !RegExp(r'^(?:0|\+?254)[17][0-9]{8}$')
            .hasMatch(_phone.replaceAll(RegExp('[ -]'), ''))) {
      throw const FormatException();
    }
  }
  final String _phone;
  final String _id = const Uuid().v4();

  Map<String, String> verificationBody(String code) {
    if (!RegExp(r'^[0-9]{6}$').hasMatch(code)) throw const AuthFailure();
    return {...requestBody, 'attempt_id': const Uuid().v4(), 'code': code};
  }

  Map<String, String> get requestBody => {'phone': _phone, 'request_id': _id};
}

/// Never forward server bodies, platform diagnostics or request data.
final class AuthFailure implements Exception {
  const AuthFailure([this.status]);
  final int? status;
}

abstract interface class PhoneLogin {
  Future<void> request(LoginChallenge challenge);
  Future<void> verify(LoginChallenge challenge, String code);
}
