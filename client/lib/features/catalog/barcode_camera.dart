import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';

import 'ean_reader.dart';

abstract interface class BarcodeCamera {
  Future<void> start(ValueChanged<String> onRead);
  Widget preview();
  Future<void> stop();
}

/// Single session. A pending permission request may resolve after cancellation.
final class DeviceCamera implements BarcodeCamera {
  CameraController? _camera;
  bool _closed = false;

  @override
  Future<void> start(ValueChanged<String> onRead) async {
    final devices = await availableCameras();
    if (_closed) return;
    final device = devices.firstWhere(
      (d) => d.lensDirection == CameraLensDirection.back,
      orElse: () => devices.first,
    );
    final camera = CameraController(
      device,
      ResolutionPreset.medium,
      enableAudio: false,
      imageFormatGroup: kIsWeb ? null : ImageFormatGroup.yuv420,
    );
    try {
      await camera.initialize();
      if (_closed) return;
      final elapsed = Stopwatch();
      await camera.startImageStream((frame) {
        if (_closed ||
            frame.planes.isEmpty ||
            (elapsed.isRunning && elapsed.elapsedMilliseconds < 200))
          return;
        elapsed
          ..reset()
          ..start();
        final plane = frame.planes.first;
        final rgba = frame.format.raw == 'rgba8888';
        if (!rgba && frame.format.group != ImageFormatGroup.yuv420) return;
        final code = scanFrame(
          plane.bytes,
          frame.width,
          frame.height,
          plane.bytesPerRow,
          rgba ? 4 : 1,
        );
        if (code != null) onRead(code);
      });
      if (!_closed) _camera = camera;
    } finally {
      if (_camera == null) await _release(camera);
    }
  }

  @override
  Widget preview() => CameraPreview(_camera!);

  static Future<void> _release(CameraController camera) async {
    try {
      if (camera.value.isStreamingImages) await camera.stopImageStream();
    } finally {
      await camera.dispose();
    }
  }

  @override
  Future<void> stop() async {
    _closed = true;
    final camera = _camera;
    _camera = null;
    if (camera != null) await _release(camera);
  }
}
