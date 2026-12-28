final class CsvPickFailure implements Exception {
  const CsvPickFailure({this.oversized = false});
  final bool oversized;
}
