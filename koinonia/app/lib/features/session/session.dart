import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/errors/error_mapper.dart';
import '../auth/application/auth_providers.dart';
import '../auth/domain/auth_user.dart';
import '../profile/application/profile_providers.dart';
import '../profile/domain/user_profile.dart';

/// Where the person is on the way into the app. The router turns this into a
/// screen, so there is exactly one place that decides who can see what.
@immutable
sealed class SessionState {
  const SessionState();
}

/// Still finding out (startup, or waiting for the profile).
final class SessionLoading extends SessionState {
  const SessionLoading();
}

/// The account or profile could not be read. Offers a retry.
final class SessionFailed extends SessionState {
  const SessionFailed(this.message);
  final String message;
}

final class SessionSignedOut extends SessionState {
  const SessionSignedOut();
}

final class SessionNeedsVerification extends SessionState {
  const SessionNeedsVerification(this.user);
  final AuthUser user;
}

/// Verified, but the profile is missing ([profile] null) or unfinished.
final class SessionNeedsOnboarding extends SessionState {
  const SessionNeedsOnboarding(this.user, this.profile);
  final AuthUser user;
  final UserProfile? profile;
}

final class SessionReady extends SessionState {
  const SessionReady(this.user, this.profile);
  final AuthUser user;
  final UserProfile profile;
}

/// Pure so every combination can be unit tested.
SessionState resolveSession(
  AsyncValue<AuthUser?> auth,
  AsyncValue<UserProfile?> Function() profile,
) {
  if (!auth.hasValue) {
    return auth.hasError
        ? SessionFailed(ErrorMapper.map(auth.error!).message)
        : const SessionLoading();
  }
  final user = auth.value;
  if (user == null) return const SessionSignedOut();
  if (!user.emailVerified) return SessionNeedsVerification(user);

  final p = profile();
  // While the listener restarts, `value` may still hold the previous
  // account's profile. Only trust data that belongs to this user.
  final value = p.value;
  if (value != null && value.uid == user.uid) {
    return value.onboardingCompleted
        ? SessionReady(user, value)
        : SessionNeedsOnboarding(user, value);
  }
  if (p.isLoading) return const SessionLoading();
  if (p.hasError) return SessionFailed(ErrorMapper.map(p.error!).message);
  return SessionNeedsOnboarding(user, null);
}

final sessionProvider = Provider<SessionState>(
  (ref) => resolveSession(
    ref.watch(authUserProvider),
    () => ref.watch(myProfileProvider),
  ),
);
