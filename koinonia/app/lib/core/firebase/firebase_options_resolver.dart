import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/foundation.dart';

import '../config/app_environment.dart';
import 'options/firebase_options_dev.dart' as dev;
import 'options/firebase_options_prod.dart' as prod;
import 'options/firebase_options_staging.dart' as staging;

/// Project ID used with the Local Emulator Suite. Firebase treats any
/// project ID starting with `demo-` as offline-only: the emulators accept it
/// and no request can reach a real project.
const String kEmulatorProjectId = 'demo-koinonia';

/// Returns the [FirebaseOptions] for [env] on the current platform.
///
/// Throws [FirebaseNotConfiguredException] (from the placeholder option
/// files) when a real environment has not been configured yet.
FirebaseOptions firebaseOptionsFor(AppEnvironment env) {
  switch (env) {
    case AppEnvironment.emulator:
      return _emulatorOptions;
    case AppEnvironment.dev:
      return dev.DefaultFirebaseOptions.currentPlatform;
    case AppEnvironment.staging:
      return staging.DefaultFirebaseOptions.currentPlatform;
    case AppEnvironment.prod:
      return prod.DefaultFirebaseOptions.currentPlatform;
  }
}

/// Offline-only options for the `demo-koinonia` emulator project. These are
/// not credentials: the values only need the right shape for the SDKs to
/// start, and the emulators ignore them.
FirebaseOptions get _emulatorOptions {
  final platform = kIsWeb ? 'web' : defaultTargetPlatform.name.toLowerCase();
  return FirebaseOptions(
    apiKey: 'demo-api-key',
    appId: '1:000000000000:$platform:0000000000000000',
    messagingSenderId: '000000000000',
    projectId: kEmulatorProjectId,
    storageBucket: '$kEmulatorProjectId.appspot.com',
    iosBundleId: 'app.koinonia.koinonia',
  );
}
