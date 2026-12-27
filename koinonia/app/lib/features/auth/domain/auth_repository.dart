import 'auth_user.dart';

/// Account operations. Every method throws an `AppException` on failure.
abstract interface class AuthRepository {
  /// Emits on sign-in, sign-out and account changes such as the email
  /// address becoming verified.
  Stream<AuthUser?> watchUser();

  Future<void> signInWithEmail({
    required String email,
    required String password,
  });

  /// Creates the account and sends the verification email.
  Future<void> register({
    required String name,
    required String email,
    required String password,
  });

  Future<void> signInWithGoogle();

  /// Succeeds even when no account exists, so the UI cannot be used to find
  /// out who has registered.
  Future<void> sendPasswordReset(String email);

  Future<void> sendVerificationEmail();

  /// Re-reads the account from the server. Returns whether the email is now
  /// verified.
  Future<bool> refreshEmailVerified();

  /// Confirms identity before a sensitive action. [password] is required for
  /// password accounts and ignored for Google accounts.
  Future<void> reauthenticate({String? password});

  Future<void> updatePassword(String newPassword);

  Future<void> signOut();
}
