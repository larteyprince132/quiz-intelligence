import 'package:cloud_functions/cloud_functions.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';

import 'app_exception.dart';

/// Converts SDK errors into user-facing [AppException]s.
///
/// Messages avoid revealing whether an email address has an account
/// ("user-not-found" and "wrong-password" read the same) to make account
/// enumeration harder.
abstract final class ErrorMapper {
  static AppException map(Object error) {
    if (error is AppException) return error;
    if (error is FirebaseAuthException) return _auth(error);
    if (error is FirebaseFunctionsException) return _functions(error);
    if (error is FirebaseException) return _firebase(error);
    return UnknownException(
      'unknown',
      'Something went wrong. Please try again.',
      cause: error,
    );
  }

  static AppException _auth(FirebaseAuthException e) {
    switch (e.code) {
      case 'invalid-email':
        return AuthException(e.code, 'That email address doesn’t look right.',
            cause: e);
      case 'user-not-found':
      case 'wrong-password':
      case 'invalid-credential':
      case 'INVALID_LOGIN_CREDENTIALS':
        return AuthException(
            'invalid-credential', 'Incorrect email or password.',
            cause: e);
      case 'user-disabled':
        return AuthException(
            e.code, 'This account has been disabled. Contact support for help.',
            cause: e);
      case 'email-already-in-use':
        return AuthException(e.code,
            'An account already exists for this email. Try signing in instead.',
            cause: e);
      case 'weak-password':
        return AuthException(e.code, 'Please choose a stronger password.',
            cause: e);
      case 'too-many-requests':
        return AuthException(e.code,
            'Too many attempts. Please wait a few minutes and try again.',
            cause: e);
      case 'requires-recent-login':
      case 'user-token-expired':
        return AuthException('requires-recent-login',
            'For your security, please confirm it’s you by signing in again.',
            cause: e);
      case 'account-exists-with-different-credential':
        return AuthException(e.code,
            'This email is already linked to a different sign-in method.',
            cause: e);
      case 'operation-not-allowed':
        return AuthException(
            e.code, 'This sign-in method isn’t enabled yet.',
            cause: e);
      case 'popup-closed-by-user':
      case 'cancelled-popup-request':
      case 'web-context-cancelled':
        return AuthException('cancelled', 'Sign-in was cancelled.', cause: e);
      case 'network-request-failed':
        return NetworkException(e.code, _offline, cause: e);
      default:
        return AuthException(
            e.code, 'We couldn’t sign you in. Please try again.',
            cause: e);
    }
  }

  static AppException _functions(FirebaseFunctionsException e) {
    switch (e.code) {
      case 'unauthenticated':
        return AuthException('requires-recent-login',
            'Please sign in again to continue.',
            cause: e);
      case 'permission-denied':
        return PermissionException(
            e.code, e.message ?? 'You don’t have permission to do that.',
            cause: e);
      case 'failed-precondition':
        if (e.message?.contains('recent') ?? false) {
          return AuthException('requires-recent-login',
              'For your security, please confirm it’s you by signing in again.',
              cause: e);
        }
        return ValidationException(e.code, e.message ?? _generic, cause: e);
      case 'invalid-argument':
      case 'already-exists':
        return ValidationException(e.code, e.message ?? _generic, cause: e);
      case 'unavailable':
      case 'deadline-exceeded':
        return NetworkException(e.code, _offline, cause: e);
      case 'resource-exhausted':
        return PermissionException(e.code,
            'You’re doing that a lot. Please wait a moment and try again.',
            cause: e);
      default:
        return UnknownException(e.code, _generic, cause: e);
    }
  }

  static AppException _firebase(FirebaseException e) {
    switch (e.code) {
      case 'permission-denied':
      case 'unauthorized':
      case 'unauthenticated':
        return PermissionException(
            e.code, 'You don’t have permission to do that.',
            cause: e);
      case 'unavailable':
      case 'deadline-exceeded':
      case 'retry-limit-exceeded':
        return NetworkException(e.code, _offline, cause: e);
      case 'already-exists':
        return ValidationException(e.code, 'That already exists.', cause: e);
      case 'resource-exhausted':
      case 'quota-exceeded':
        return PermissionException(e.code,
            'You’re doing that a lot. Please wait a moment and try again.',
            cause: e);
      case 'canceled':
        return UnknownException(e.code, 'The upload was cancelled.', cause: e);
      default:
        return UnknownException(e.code, _generic, cause: e);
    }
  }

  static const _offline =
      'You appear to be offline. Check your connection and try again.';
  static const _generic = 'Something went wrong. Please try again.';
}
