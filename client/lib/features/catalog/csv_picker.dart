import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';

import 'csv_pick_failure.dart';
import 'csv_picker_android.dart'
    if (dart.library.js_interop) 'csv_picker_web.dart';
import 'product_import.dart';

export 'csv_pick_failure.dart';

Future<Uint8List?> chooseCsv() async {
  try {
    final file = await pickBytes(ProductPreview.maxFileBytes)
        .timeout(const Duration(minutes: 5));
    if (file == null) return null;
    if (file.length > ProductPreview.maxFileBytes)
      throw const CsvPickFailure(oversized: true);
    if (file.isEmpty || file.contains(0) || utf8.decode(file).isEmpty)
      throw const CsvPickFailure();
    return file;
  } on PlatformException catch (e) {
    throw CsvPickFailure(oversized: e.code == 'too_large');
  } on CsvPickFailure {
    rethrow;
  } catch (_) {
    throw const CsvPickFailure();
  }
}
