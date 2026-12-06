import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

import 'package:web/web.dart' as web;

Future<bool> triggerBytesDownload(
  Uint8List bytes,
  String filename,
  String mimeType,
) async {
  final blob = web.Blob(
    [bytes.toJS].toJS,
    web.BlobPropertyBag(type: mimeType),
  );
  final url = web.URL.createObjectURL(blob);
  final anchor = web.HTMLAnchorElement()
    ..href = url
    ..download = filename
    ..style.display = 'none';
  web.document.body?.append(anchor);
  anchor.click();
  anchor.remove();
  web.URL.revokeObjectURL(url);
  return true;
}

Future<({String name, Uint8List bytes})?> pickVideoClipFile() async {
  final completer = Completer<({String name, Uint8List bytes})?>();
  final input = web.HTMLInputElement()
    ..type = 'file'
    ..accept = 'video/mp4,video/quicktime,video/x-msvideo,video/*';

  input.onChange.listen((_) async {
    final files = input.files;
    if (files == null || files.length == 0) {
      if (!completer.isCompleted) completer.complete(null);
      return;
    }
    final file = files.item(0);
    if (file == null) {
      if (!completer.isCompleted) completer.complete(null);
      return;
    }
    final buffer = await file.arrayBuffer().toDart;
    final bytes = buffer.toDart.asUint8List();
    if (!completer.isCompleted) {
      completer.complete((name: file.name, bytes: bytes));
    }
  });

  input.click();
  return completer.future;
}
