import 'package:firebase_auth/firebase_auth.dart';
import 'package:google_sign_in/google_sign_in.dart';

import '../../../core/errors/app_exception.dart';

/// Obtains a Firebase credential from the device's Google account picker.
class GoogleAuthClient {
  GoogleAuthClient([GoogleSignIn? googleSignIn])
    : _google = googleSignIn ?? GoogleSignIn.instance;

  /// Web client ID from the Firebase console. Android reads it from
  /// google-services.json, so this is only needed when that is missing.
  static const _serverClientId = String.fromEnvironment(
    'GOOGLE_SERVER_CLIENT_ID',
  );

  final GoogleSignIn _google;
  Future<void>? _initialized;

  Future<void> _ensureInitialized() async {
    try {
      await (_initialized ??= _google.initialize(
        serverClientId: _serverClientId.isEmpty ? null : _serverClientId,
      ));
    } on Object {
      _initialized = null; // Allow another attempt.
      rethrow;
    }
  }

  Future<AuthCredential> getCredential() async {
    try {
      await _ensureInitialized();
      final account = await _google.authenticate();
      final idToken = account.authentication.idToken;
      if (idToken == null) {
        throw const AuthException(
          'google-no-token',
          'Google didn’t complete the sign-in. Please try again.',
        );
      }
      return GoogleAuthProvider.credential(idToken: idToken);
    } on GoogleSignInException catch (e) {
      switch (e.code) {
        case GoogleSignInExceptionCode.canceled:
        case GoogleSignInExceptionCode.interrupted:
          throw AuthException('cancelled', 'Sign-in was cancelled.', cause: e);
        case GoogleSignInExceptionCode.clientConfigurationError:
        case GoogleSignInExceptionCode.providerConfigurationError:
          throw AuthException(
            'google-not-configured',
            'Google Sign-In isn’t set up for this build. Use email instead.',
            cause: e,
          );
        default:
          throw AuthException(
            'google-failed',
            'Google Sign-In didn’t work. Please try again.',
            cause: e,
          );
      }
    }
  }

  /// Forgets the chosen account so the picker appears next time.
  Future<void> signOut() async {
    // Nothing to clear if Google was never used in this session.
    if (_initialized == null) return;
    await _google.signOut();
  }
}
