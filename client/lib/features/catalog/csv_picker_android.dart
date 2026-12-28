import 'package:flutter/services.dart';

const _channel = MethodChannel('ke.shop.ideal_invention/csv');
Future<Uint8List?> pickBytes(int limit) =>
    _channel.invokeMethod<Uint8List>('choose');
