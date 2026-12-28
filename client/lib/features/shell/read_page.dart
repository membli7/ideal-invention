import 'dart:async';

import 'package:http/http.dart' as http;

import '../accounts/login_challenge.dart';

/// A failed connection is not proof of an empty page.
final class ShopOffline implements Exception {
  const ShopOffline();
}

final _cursor = RegExp(r'^[!-~]{1,512}$');

enum ReadMedia {
  json('application/json'),
  jpeg('image/jpeg');

  const ReadMedia(this.type);
  final String type;
}

Future<T> readPage<T>(
  http.Client client,
  Uri origin, {
  required String path,
  required String? cursor,
  required String? access,
  required int limit,
  required T Function(List<int>, String?, Map<String, String>) decode,
  Map<String, String> filters = const {},
  ReadMedia media = ReadMedia.json,
}) async {
  if (origin.scheme != 'https' ||
      origin.host.isEmpty ||
      origin.userInfo.isNotEmpty ||
      origin.hasQuery ||
      origin.hasFragment ||
      !{'', '/'}.contains(origin.path) ||
      (cursor != null && !_cursor.hasMatch(cursor))) {
    throw const AuthFailure();
  }

  final query = {...filters, if (cursor != null) 'cursor': cursor};
  final target = origin.replace(
    path: path,
    queryParameters: query.isEmpty ? null : query,
  );
  final abort = Completer<void>();
  final request = http.AbortableRequest(
    'GET',
    target,
    abortTrigger: abort.future,
  )..followRedirects = false;
  if (access != null) request.headers['authorization'] = 'Bearer $access';

  Future<T> receive() async {
    final response = await client.send(request);
    if (response.statusCode != 200) throw AuthFailure(response.statusCode);
    if (response.headers['content-type']?.split(';').first.trim() !=
        media.type) {
      throw const AuthFailure();
    }
    final bytes = <int>[];
    await for (final chunk in response.stream) {
      if (bytes.length + chunk.length > limit) throw const AuthFailure();
      bytes.addAll(chunk);
    }
    return decode(bytes, cursor, response.headers);
  }

  try {
    return await receive().timeout(const Duration(seconds: 15));
  } on TimeoutException {
    throw const ShopOffline();
  } on http.ClientException {
    throw const ShopOffline();
  } on AuthFailure {
    rethrow;
  } on Exception {
    throw const AuthFailure();
  } finally {
    abort.complete();
  }
}
