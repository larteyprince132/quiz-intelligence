// PLACEHOLDER — replace by running (from koinonia/app):
//
//   flutterfire configure --project=<your-staging-project-id> \
//     --out=lib/core/firebase/options/firebase_options_staging.dart \
//     --platforms=android,ios,web
//
// See koinonia/README.md → "Connect a real Firebase project".
// No real Firebase configuration has been committed for 'staging'.
// ignore_for_file: type=lint

import 'package:firebase_core/firebase_core.dart';

import '../firebase_not_configured.dart';

class DefaultFirebaseOptions {
  static FirebaseOptions get currentPlatform =>
      throw const FirebaseNotConfiguredException('staging');
}
