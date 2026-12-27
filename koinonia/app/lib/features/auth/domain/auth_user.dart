import 'package:flutter/foundation.dart';

/// The signed-in account, independent of Firebase types.
@immutable
class AuthUser {
  const AuthUser({
    required this.uid,
    required this.emailVerified,
    this.email,
    this.displayName,
    this.photoUrl,
    this.hasPassword = false,
    this.hasGoogle = false,
  });

  final String uid;
  final String? email;
  final String? displayName;
  final String? photoUrl;
  final bool emailVerified;

  /// Which sign-in methods are linked; decides how to re-authenticate.
  final bool hasPassword;
  final bool hasGoogle;

  @override
  bool operator ==(Object other) =>
      other is AuthUser &&
      other.uid == uid &&
      other.email == email &&
      other.displayName == displayName &&
      other.photoUrl == photoUrl &&
      other.emailVerified == emailVerified &&
      other.hasPassword == hasPassword &&
      other.hasGoogle == hasGoogle;

  @override
  int get hashCode => Object.hash(
    uid,
    email,
    displayName,
    photoUrl,
    emailVerified,
    hasPassword,
    hasGoogle,
  );
}
