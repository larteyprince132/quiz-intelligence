import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:cloud_functions/cloud_functions.dart';
import 'package:firebase_analytics/firebase_analytics.dart';
import 'package:firebase_app_check/firebase_app_check.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_crashlytics/firebase_crashlytics.dart';
import 'package:firebase_storage/firebase_storage.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../core/config/app_environment.dart';
import '../core/errors/app_exception.dart';
import '../core/firebase/firebase_not_configured.dart';
import '../core/firebase/firebase_options_resolver.dart';
import '../core/firebase/firebase_providers.dart';
import '../core/services/preferences.dart';
import '../core/services/telemetry.dart';
import 'app.dart';
import 'setup_required_app.dart';

/// Starts Firebase, then the app. If this build has no Firebase
/// configuration, shows what to do instead of crashing.
Future<void> bootstrap() async {
  WidgetsFlutterBinding.ensureInitialized();
  _registerFontLicences();

  final env = AppEnvironment.current;
  try {
    await Firebase.initializeApp(options: firebaseOptionsFor(env));
  } on FirebaseNotConfiguredException catch (e) {
    runApp(SetupRequiredApp(environment: e.environment));
    return;
  }

  // Give up on uploads after 30 s rather than the default 10 minutes, so a
  // lost connection becomes a clear error the user can retry.
  FirebaseStorage.instance.setMaxUploadRetryTime(const Duration(seconds: 30));

  if (env.usesEmulators) {
    await _connectToEmulators();
  } else {
    await _activateAppCheck();
  }

  final prefs = await SharedPreferences.getInstance();
  final telemetry = env.usesEmulators
      ? Telemetry(enabled: false, prefs: prefs)
      : Telemetry(
          enabled: true,
          prefs: prefs,
          analytics: FirebaseAnalytics.instance,
          // Crashlytics has no web support.
          crashlytics: kIsWeb ? null : FirebaseCrashlytics.instance,
        );
  await telemetry.applyStoredConsent();

  FlutterError.onError = (details) {
    FlutterError.presentError(details);
    telemetry.recordError(details.exception, details.stack, reason: 'flutter');
  };
  PlatformDispatcher.instance.onError = (error, stack) {
    telemetry.recordError(error, stack, reason: 'uncaught');
    return true;
  };

  runApp(
    ProviderScope(
      retry: retryPolicy,
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        telemetryProvider.overrideWithValue(telemetry),
      ],
      child: const KoinoniaApp(),
    ),
  );
}

/// Retries only connection problems, with backoff. Repeating a request the
/// server refused would just waste reads.
Duration? retryPolicy(int retryCount, Object error) {
  if (error is! NetworkException || retryCount >= 5) return null;
  return Duration(seconds: 1 << retryCount);
}

Future<void> _connectToEmulators() async {
  const host = AppEnvironment.emulatorHost;
  await FirebaseAuth.instance.useAuthEmulator(host, 9099);
  FirebaseFirestore.instance.useFirestoreEmulator(host, 8080);
  await FirebaseStorage.instance.useStorageEmulator(host, 9199);
  FirebaseFunctions.instanceFor(
    region: kFunctionsRegion,
  ).useFunctionsEmulator(host, 5001);
}

/// Proves to the backend that requests come from a genuine copy of the app.
/// Debug builds print a token to register in the Firebase console.
Future<void> _activateAppCheck() async {
  const siteKey = String.fromEnvironment('RECAPTCHA_SITE_KEY');
  await FirebaseAppCheck.instance.activate(
    providerWeb: kDebugMode
        ? WebDebugProvider()
        : (siteKey.isEmpty ? null : ReCaptchaV3Provider(siteKey)),
    providerAndroid: kDebugMode
        ? const AndroidDebugProvider()
        : const AndroidPlayIntegrityProvider(),
    providerApple: kDebugMode
        ? const AppleDebugProvider()
        : const AppleAppAttestWithDeviceCheckFallbackProvider(),
  );
}

void _registerFontLicences() {
  LicenseRegistry.addLicense(() async* {
    for (final font in ['Manrope', 'Newsreader']) {
      yield LicenseEntryWithLineBreaks([
        font,
      ], await rootBundle.loadString('assets/licenses/OFL-$font.txt'));
    }
  });
}
