import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

const csvFile =
    'name_en,name_sw,unit,barcode,sell_price_kes,reorder_level\nRice,Mchele,kg,00123,25.00,2';
void fakePicker(WidgetTester t, {Future<Uint8List?> Function()? select}) {
  const channel = MethodChannel('ke.shop.ideal_invention/csv');
  final messenger = t.binding.defaultBinaryMessenger;
  messenger.setMockMethodCallHandler(
    channel,
    (_) async => select == null ? utf8.encode(csvFile) : await select(),
  );
  addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
}

http.Response respondToImport(http.Request r) {
  expect(r.method, 'POST');
  const json = {'content-type': 'application/json'};
  if (r.url.path.endsWith('/preview')) {
    expect(utf8.decode(r.bodyBytes), csvFile);
    return http.Response(
      jsonEncode({
        'rows': [
          {
            'line': 2,
            'fields': {
              'name_en': 'Rice',
              'name_sw': 'Mchele',
              'unit': 'kg',
              'barcode': '00123',
              'sell_price_cents': '2500',
              'reorder_thousandths': '2000',
            },
          },
        ],
      }),
      200,
      headers: json,
    );
  }
  expect(r.url.path, endsWith('/confirm'));
  return http.Response(
    jsonEncode({'ids': jsonDecode(r.body)['request_ids']}),
    201,
    headers: json,
  );
}
