import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

Map<String, String> messages(String locale) {
  final file = File('lib/l10n/app_$locale.arb');
  final data = jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
  expect(data['@@locale'], locale, reason: file.path);
  final result = <String, String>{};
  for (final key in data.keys.where((key) => !key.startsWith('@'))) {
    final value = data[key] as String;
    expect(value.trim(), isNotEmpty, reason: '$locale.$key');
    result[key] = value;
  }
  expect(result, isNotEmpty);
  return result;
}

void main() {
  test('English and Swahili have the same nonempty messages', () {
    final en = messages('en');
    final sw = messages('sw');
    expect(
      en.keys.toSet().difference(sw.keys.toSet()),
      isEmpty,
      reason: 'Missing Swahili messages',
    );
    expect(
      sw.keys.toSet().difference(en.keys.toSet()),
      isEmpty,
      reason: 'Missing English messages',
    );
  });
}
