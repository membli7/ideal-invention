import 'dart:convert';

import 'package:uuid/uuid.dart';

import 'product_page.dart';

enum RowIssue {
  invalid_product,
  columns,
  duplicate_barcode,
  barcode_taken,
  sell_price_kes,
  reorder_level,
}

final class ImportRow {
  const ImportRow._(this.line, this.fields, this.error);
  final int line;
  final Map<String, String>? fields;
  final RowIssue? error;
}

final class ProductPreview {
  ProductPreview._(this.rows, this._file);
  final List<ImportRow> rows;
  final String _file;
  static const maxFileBytes = 131072;
  static const maxReplyBytes = 524288;

  bool get canConfirm => rows.every((r) => r.error == null);
  late final List<String> _ids = List.unmodifiable([
    for (final _ in rows) const Uuid().v4(),
  ]);

  Map<String, Object> confirmBody() {
    if (!canConfirm) throw StateError('invalid_preview');
    return {'csv': _file, 'request_ids': _ids};
  }

  void verify(List<int> bytes) {
    if (!canConfirm || bytes.length > 16384) throw const FormatException();
    final Object? value = jsonDecode(utf8.decode(bytes));
    if (value case {'ids': List<Object?> ids}
        when value.length == 1 && ids.length == _ids.length) {
      for (final (i, id) in ids.indexed) {
        if (_ids[i] != id) throw const FormatException();
      }
      return;
    }
    throw const FormatException();
  }

  static ProductPreview decode(List<int> file, List<int> bytes) {
    if (file.isEmpty ||
        file.length > maxFileBytes ||
        bytes.length > maxReplyBytes)
      throw const FormatException();
    // The UTF-8 decoder removes an initial BOM. Retain the reviewed file.
    final decoded = utf8.decode(file);
    final hasBom =
        file.length >= 3 &&
        file[0] == 0xef &&
        file[1] == 0xbb &&
        file[2] == 0xbf;
    final csv = hasBom ? '\ufeff$decoded' : decoded;
    if (decoded.isEmpty || csv.contains('\x00')) throw const FormatException();
    final Object? value = jsonDecode(utf8.decode(bytes));
    if (value case {'rows': List<Object?> rows}
        when value.length == 1 && rows.isNotEmpty && rows.length <= 200) {
      final results = <ImportRow>[];
      final codes = <String>{};
      int previous = 1;
      for (final row in rows) {
        if (row case {'line': int line}
            when row.length == 2 && line > previous && line <= maxFileBytes) {
          previous = line;
          if (row['error'] case String code) {
            final issue = RowIssue.values
                .where((e) => e.name == code)
                .singleOrNull;
            if (issue == null) throw const FormatException();
            results.add(ImportRow._(line, null, issue));
            continue;
          }
          if (row['fields'] case Map<String, Object?> fields
              when fields.values.every((v) => v is String)) {
            final data = Map<String, String>.unmodifiable(fields);
            validatePreviewFields(data);
            final code = data['barcode']!;
            if (code.isNotEmpty && !codes.add(code))
              throw const FormatException();
            results.add(ImportRow._(line, data, null));
            continue;
          }
        }
        throw const FormatException();
      }
      return ProductPreview._(List.unmodifiable(results), csv);
    }
    throw const FormatException();
  }
}
