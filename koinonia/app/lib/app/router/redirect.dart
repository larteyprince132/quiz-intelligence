import '../../features/session/session.dart';
import 'routes.dart';

/// Decides whether [path] is allowed for [session]; returns where to go
/// instead, or null to stay. Pure and unit tested.
///
/// [from] is the deep link remembered from before sign-in, if any.
String? resolveRedirect(SessionState session, String path, {String? from}) {
  String? go(String target) => path == target ? null : target;

  switch (session) {
    case SessionLoading():
    case SessionFailed():
      return go(Routes.splash);
    case SessionSignedOut():
      return Routes.signedOut.contains(path) ? null : Routes.welcome;
    case SessionNeedsVerification():
      return go(Routes.verifyEmail);
    case SessionNeedsOnboarding():
      return go(Routes.onboarding);
    case SessionReady():
      if (!Routes.entry.contains(path)) return null;
      return isSafeReturnPath(from) ? from : Routes.home;
  }
}

/// Only in-app paths may be restored after sign-in, never other sites
/// (`//evil.example`) or the entry screens themselves.
bool isSafeReturnPath(String? path) =>
    path != null &&
    path.startsWith('/') &&
    !path.startsWith('//') &&
    !path.contains(r'\') &&
    !Routes.entry.contains(Uri.tryParse(path)?.path ?? Routes.splash);
