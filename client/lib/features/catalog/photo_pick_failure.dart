class PhotoPickFailure implements Exception {
  const PhotoPickFailure({this.oversized = false});
  final bool oversized;
}
