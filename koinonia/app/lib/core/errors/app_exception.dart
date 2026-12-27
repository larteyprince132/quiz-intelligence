/// An error that is safe to show to the user.
///
/// Data-layer code converts SDK exceptions (Firebase, platform channels…)
/// into [AppException]s so the presentation layer never has to know about
/// Firebase error codes. [message] is user-facing; [code] is for logs and
/// tests.
sealed class AppException implements Exception {
  const AppException(this.code, this.message, {this.cause});

  final String code;
  final String message;
  final Object? cause;

  @override
  String toString() => '$runtimeType($code): $message';
}

/// Sign-in, registration and credential problems.
final class AuthException extends AppException {
  const AuthException(super.code, super.message, {super.cause});

  /// The user closed the Google account picker. UI should stay silent.
  bool get isCancelled => code == 'cancelled';

  /// The operation needs a fresh sign-in (account deletion, password change).
  bool get requiresRecentLogin => code == 'requires-recent-login';
}

/// A write was rejected because the input broke a rule (e.g. username taken).
final class ValidationException extends AppException {
  const ValidationException(super.code, super.message, {super.cause});
}

/// The backend refused the request (security rules, App Check, role checks).
final class PermissionException extends AppException {
  const PermissionException(super.code, super.message, {super.cause});
}

/// No connection, timeouts, or the backend being unavailable.
final class NetworkException extends AppException {
  const NetworkException(super.code, super.message, {super.cause});
}

/// Anything we did not anticipate. Logged with its [cause].
final class UnknownException extends AppException {
  const UnknownException(super.code, super.message, {super.cause});
}
