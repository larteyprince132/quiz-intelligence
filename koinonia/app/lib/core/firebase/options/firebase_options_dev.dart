// PLACEHOLDER — replace by running (from koinonia/app):
//
//   flutterfire configure --project=<your-dev-project-id> \
//     --out=lib/core/firebase/options/firebase_options_dev.dart \
//     --platforms=android,ios,web
//
// See koinonia/README.md → "Connect a real Firebase project".
// No real Firebase configuration has been committed for 'dev'.
// ignore_for_file: type=lint

import 'package:firebase_core/firebase_core.dart';

import '../firebase_not_configured.dart';

class DefaultFirebaseOptions {
  static FirebaseOptions get currentPlatform =>
      throw const FirebaseNotConfiguredException('dev');
}
