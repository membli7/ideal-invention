import 'dart:convert';

import 'package:http/http.dart' as http;

const purchaseId = '32345678-1234-4234-8234-123456789abc';
const receiptId = '42345678-1234-4234-8234-123456789abc';
const assignmentId = '52345678-1234-4234-8234-123456789abc';

http.Response purchaseReply(Object value) => http.Response.bytes(
  utf8.encode(jsonEncode(value)),
  200,
  headers: {'content-type': 'application/json'},
);

http.Response historyReply(String state, {String? next}) => purchaseReply({
  'purchases': [
    if (state != 'empty')
      {
        'id': purchaseId,
        'supplier': 'Tea farm',
        'created_at': '2026-12-29T21:10:00.123456Z',
        'total_cents': '121',
        'lines': [
          {
            'product_id': '22345678-1234-4234-8234-123456789abc',
            'unit': 'kg',
            'quantity_thousandths': '1250',
            'name_en': 'Tea',
            'name_sw': 'Chai',
            'cost_cents': '121',
          },
        ],
        'assignment_id': state == 'paging' ? assignmentId : null,
        'receipt_id': const {'received', 'reversed'}.contains(state)
            ? receiptId
            : null,
        'reversed': state == 'reversed',
      },
  ],
  'next': next,
});
