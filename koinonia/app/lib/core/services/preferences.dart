import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Device-local key/value storage. Loaded once in bootstrap and injected
/// with `overrideWithValue`, so reads are synchronous everywhere else.
final sharedPreferencesProvider = Provider<SharedPreferences>(
  (ref) => throw UnimplementedError(
    'sharedPreferencesProvider must be overridden in bootstrap or tests.',
  ),
);

/// Keys for values stored on the device (never synced, never sensitive).
abstract final class PrefKeys {
  static const themeMode = 'appearance.themeMode';
  static const analyticsConsent = 'privacy.analyticsConsent';
  static const crashReportsConsent = 'privacy.crashReportsConsent';
}
