import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

import 'csv_pick_failure.dart';

@JS('document.createElement')
external _Input _create(String tag);

extension type _Input(JSObject _) implements JSObject {
  external set type(String value);
  external set accept(String value);
  external set onchange(JSFunction? value);
  external set oncancel(JSFunction? value);
  external void click();
  external _Files? get files;
}

extension type _Files(JSObject _) implements JSObject {
  external LocalFile? item(int i);
}

extension type LocalFile(JSObject _) implements JSObject {
  external int get size;
  external JSPromise<JSArrayBuffer> arrayBuffer();
}

Future<Uint8List?> pickBytes(int limit) async {
  final file = await chooseLocalFile('.csv,text/csv');
  if (file == null) return null;
  if (file.size > limit) throw const CsvPickFailure(oversized: true);
  return (await file.arrayBuffer().toDart).toDart.asUint8List();
}

Future<LocalFile?> chooseLocalFile(String accept) async {
  final input = _create('input')
    ..type = 'file'
    ..accept = accept;
  final choice = Completer<LocalFile?>();
  void done(LocalFile? value) {
    if (!choice.isCompleted) choice.complete(value);
  }

  input.onchange = (() {
    done(input.files?.item(0));
  }).toJS;
  input.oncancel = (() {
    done(null);
  }).toJS;
  try {
    input.click();
    return await choice.future.timeout(const Duration(minutes: 5));
  } finally {
    input.onchange = null;
    input.oncancel = null;
  }
}
