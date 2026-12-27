/// Every path in the app. Paths are stable: deep links and notifications
/// will point at them.
abstract final class Routes {
  static const splash = '/';

  static const welcome = '/welcome';
  static const signIn = '/sign-in';
  static const register = '/register';
  static const forgotPassword = '/forgot-password';
  static const verifyEmail = '/verify-email';
  static const onboarding = '/onboarding';

  static const home = '/home';
  static const bible = '/bible';
  static const community = '/community';
  static const messages = '/messages';
  static const profile = '/profile';

  static const editProfile = '/profile/edit';
  static const settings = '/settings';
  static const changePassword = '/settings/password';
  static const deleteAccount = '/settings/delete-account';

  /// Screens for people who are signed out.
  static const signedOut = {welcome, signIn, register, forgotPassword};

  /// Screens on the way in; a ready member never needs them.
  static const entry = {splash, ...signedOut, verifyEmail, onboarding};
}
