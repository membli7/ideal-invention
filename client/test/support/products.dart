import 'dart:convert';

import 'package:http/http.dart' as http;

http.Response productList({
  bool empty = false,
  bool owner = false,
  String? hint,
  String? next,
}) => http.Response(
  jsonEncode({
    'products': [
      if (!empty)
        {
          'id': '12345678-1234-4234-8234-123456789abc',
          'name_en': 'Milk',
          'name_sw': 'Maziwa',
          'unit': 'L',
          'barcode': '00123',
          'sell_price_cents': '4590',
          if (owner) ...{'version': 1, 'reorder_thousandths': '1000'},
        },
    ],
    'next': next,
  }),
  200,
  headers: {
    'content-type': 'application/json',
    if (hint != null) 'X-Can-Manage-Products': hint,
  },
);
