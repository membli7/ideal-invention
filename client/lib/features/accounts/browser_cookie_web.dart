import 'dart:js_interop';

@JS('document.cookie')
external String get browserCookies;
