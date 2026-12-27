import 'package:firebase_analytics/firebase_analytics.dart';
import 'package:firebase_crashlytics/firebase_crashlytics.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'preferences.dart';

/// Consent-aware wrapper around Analytics and Crashlytics.
///
/// Defaults:
/// * Analytics: OFF until the user opts in (Settings → Privacy).
/// * Crash reports: ON (no personal content is attached), can be turned off.
///
/// Both are always off when telemetry is unavailable (emulator builds, tests).
class Telemetry {
  Telemetry({
    required this.enabled,
    required SharedPreferences prefs,
    FirebaseAnalytics? analytics,
    FirebaseCrashlytics? crashlytics,
  })  : _prefs = prefs,
        _analytics = analytics,
        _crashlytics = crashlytics;

  /// False in emulator builds and tests: no SDK calls are made at all.
  final bool enabled;
  final SharedPreferences _prefs;
  final FirebaseAnalytics? _analytics;
  final FirebaseCrashlytics? _crashlytics;

  bool get analyticsConsent =>
      _prefs.getBool(PrefKeys.analyticsConsent) ?? false;

  bool get crashReportsConsent =>
      _prefs.getBool(PrefKeys.crashReportsConsent) ?? true;

  /// Pushes the stored consent to the SDKs. Called once at startup.
  Future<void> applyStoredConsent() async {
    if (!enabled) return;
    await _analytics?.setAnalyticsCollectionEnabled(analyticsConsent);
    await _crashlytics
        ?.setCrashlyticsCollectionEnabled(crashReportsConsent && !kDebugMode);
  }

  Future<void> setAnalyticsConsent(bool value) async {
    await _prefs.setBool(PrefKeys.analyticsConsent, value);
    if (enabled) await _analytics?.setAnalyticsCollectionEnabled(value);
  }

  Future<void> setCrashReportsConsent(bool value) async {
    await _prefs.setBool(PrefKeys.crashReportsConsent, value);
    if (enabled) {
      await _crashlytics?.setCrashlyticsCollectionEnabled(value && !kDebugMode);
    }
  }

  /// Logs a non-fatal error. Never pass user-generated content here.
  void recordError(Object error, StackTrace? stack, {String? reason}) {
    debugPrint('[error] ${reason ?? ''} $error');
    if (enabled && crashReportsConsent) {
      _crashlytics?.recordError(error, stack, reason: reason);
    }
  }

  Future<void> logEvent(String name, [Map<String, Object>? params]) async {
    if (enabled && analyticsConsent) {
      await _analytics?.logEvent(name: name, parameters: params);
    }
  }
}

final telemetryProvider = Provider<Telemetry>(
  (ref) => Telemetry(
    enabled: false,
    prefs: ref.watch(sharedPreferencesProvider),
  ),
);
