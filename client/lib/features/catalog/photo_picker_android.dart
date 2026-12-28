import 'package:flutter/services.dart';

const _channel = MethodChannel('ke.shop.ideal_invention/photo');
Future<Uint8List?> pickJpeg() => _channel.invokeMethod<Uint8List>('choose');
