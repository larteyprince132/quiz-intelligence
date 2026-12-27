import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/foundation.dart';

import '../../../core/errors/app_exception.dart';
import '../../../core/errors/error_mapper.dart';
import '../domain/auth_repository.dart';
import '../domain/auth_user.dart';
import 'google_auth_client.dart';

class FirebaseAuthRepository implements AuthRepository {
  FirebaseAuthRepository(this._auth, this._google);

  final FirebaseAuth _auth;
  final GoogleAuthClient _google;

  @override
  Stream<AuthUser?> watchUser() => _auth.userChanges().map(_toUser).distinct();

  @override
  Future<void> signInWithEmail({
    required String email,
    required String password,
  }) => _guard(
    () => _auth.signInWithEmailAndPassword(
      email: email.trim(),
      password: password,
    ),
  );

  @override
  Future<void> register({
    required String name,
    required String email,
    required String password,
  }) => _guard(() async {
    final credential = await _auth.createUserWithEmailAndPassword(
      email: email.trim(),
      password: password,
    );
    final user = credential.user!;
    // The account exists from here on. If either follow-up fails the user is
    // still registered, and can fix both from the next screens (edit name,
    // "Resend email"), so don't report registration as failed.
    try {
      await user.updateDisplayName(name.trim());
      await user.sendEmailVerification();
    } on FirebaseAuthException catch (e) {
      debugPrint('Post-registration step failed: ${e.code}');
    }
  });

  @override
  Future<void> signInWithGoogle() => _guard(() async {
    if (kIsWeb) {
      await _auth.signInWithPopup(GoogleAuthProvider());
    } else {
      await _auth.signInWithCredential(await _google.getCredential());
    }
  });

  @override
  Future<void> sendPasswordReset(String email) => _guard(() async {
    try {
      await _auth.sendPasswordResetEmail(email: email.trim());
    } on FirebaseAuthException catch (e) {
      if (e.code != 'user-not-found') rethrow;
    }
  });

  @override
  Future<void> sendVerificationEmail() =>
      _guard(() => _requireUser().sendEmailVerification());

  @override
  Future<bool> refreshEmailVerified() => _guard(() async {
    await _requireUser().reload();
    final user = _requireUser();
    if (user.emailVerified) {
      // Security rules read `email_verified` from the ID token, which was
      // issued before verification. Force a new one or writes are refused.
      await user.getIdToken(true);
    }
    return user.emailVerified;
  });

  @override
  Future<void> reauthenticate({String? password}) => _guard(() async {
    final user = _requireUser();
    if (_hasProvider(user, 'password')) {
      if (password == null || password.isEmpty) {
        throw const ValidationException(
          'password-required',
          'Enter your password to continue.',
        );
      }
      await user.reauthenticateWithCredential(
        EmailAuthProvider.credential(email: user.email!, password: password),
      );
    } else if (kIsWeb) {
      await user.reauthenticateWithPopup(GoogleAuthProvider());
    } else {
      await user.reauthenticateWithCredential(await _google.getCredential());
    }
    // Functions check `auth_time` in the token, so refresh it.
    await user.getIdToken(true);
  });

  @override
  Future<void> updatePassword(String newPassword) =>
      _guard(() => _requireUser().updatePassword(newPassword));

  @override
  Future<void> signOut() => _guard(() async {
    try {
      await _google.signOut();
    } on Object catch (e) {
      // Never let a Google hiccup keep someone signed in.
      debugPrint('Google sign-out failed: $e');
    }
    await _auth.signOut();
  });

  User _requireUser() {
    final user = _auth.currentUser;
    if (user == null) {
      throw const AuthException(
        'signed-out',
        'You’ve been signed out. Please sign in again.',
      );
    }
    return user;
  }

  static bool _hasProvider(User user, String id) =>
      user.providerData.any((p) => p.providerId == id);

  static AuthUser? _toUser(User? user) => user == null
      ? null
      : AuthUser(
          uid: user.uid,
          email: user.email,
          displayName: user.displayName,
          photoUrl: user.photoURL,
          emailVerified: user.emailVerified,
          hasPassword: _hasProvider(user, 'password'),
          hasGoogle: _hasProvider(user, 'google.com'),
        );

  Future<T> _guard<T>(Future<T> Function() action) async {
    try {
      return await action();
    } on Object catch (e, stack) {
      Error.throwWithStackTrace(ErrorMapper.map(e), stack);
    }
  }
}
