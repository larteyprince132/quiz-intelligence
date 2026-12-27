import 'daily_verses.dart';

class DailyVerse {
  const DailyVerse(this.reference, this.text);

  final String reference;
  final String text;

  /// Everyone sees the same verse on the same local calendar day.
  static DailyVerse forDate(DateTime date) {
    // Count in UTC so daylight-saving days still advance by exactly one.
    final day =
        DateTime.utc(date.year, date.month, date.day).millisecondsSinceEpoch ~/
        Duration.millisecondsPerDay;
    return kDailyVerses[day % kDailyVerses.length];
  }
}
