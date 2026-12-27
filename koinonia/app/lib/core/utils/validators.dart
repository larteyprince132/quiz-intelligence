/// Form validation shared by every screen.
///
/// Each validator returns `null` when the value is valid, or a short,
/// user-facing message otherwise — the contract `TextFormField.validator`
/// expects.
///
/// IMPORTANT: The username, display-name and bio limits are duplicated in
/// `firebase/firestore.rules`, which is the real enforcement point. Change
/// both together (see docs/DATABASE_SCHEMA.md → "Validation").
abstract final class Validators {
  static const int displayNameMax = 50;
  static const int bioMax = 160;
  static const int churchAffiliationMax = 100;
  static const int usernameMin = 3;
  static const int usernameMax = 20;
  static const int passwordMin = 8;
  static const int maxInterests = 12;

  static final RegExp _email = RegExp(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$",
  );

  /// Lowercase letters, digits and underscores, optionally separated by
  /// single dots. No leading, trailing or repeated dots.
  /// Mirrors `isValidUsername` in firestore.rules.
  static final RegExp _username = RegExp(r'^[a-z0-9_]+(\.[a-z0-9_]+)*$');

  /// Names that could be used to impersonate staff or the product.
  /// Mirrors `reservedUsernames()` in firestore.rules.
  static const Set<String> reservedUsernames = {
    'admin',
    'administrator',
    'koinonia',
    'moderator',
    'mod',
    'support',
    'help',
    'official',
    'staff',
    'team',
    'security',
    'system',
    'root',
    'null',
    'undefined',
    'me',
    'settings',
    'church',
    'churches',
    'bible',
    'prayer',
    'jesus',
    'christ',
    'god',
  };

  static String? email(String? value) {
    final v = value?.trim() ?? '';
    if (v.isEmpty) return 'Enter your email address.';
    if (v.length > 254 || !_email.hasMatch(v)) {
      return 'That email address doesn’t look right.';
    }
    return null;
  }

  /// Sign-in only checks presence; strength rules apply at registration.
  static String? passwordPresent(String? value) =>
      (value == null || value.isEmpty) ? 'Enter your password.' : null;

  static String? newPassword(String? value) {
    final v = value ?? '';
    if (v.isEmpty) return 'Choose a password.';
    if (v.length < passwordMin) {
      return 'Use at least $passwordMin characters.';
    }
    if (v.length > 128) return 'Use 128 characters or fewer.';
    final hasLetter = RegExp(r'[A-Za-z]').hasMatch(v);
    final hasDigitOrSymbol = RegExp(r'[^A-Za-z]').hasMatch(v);
    if (!hasLetter || !hasDigitOrSymbol) {
      return 'Mix letters with at least one number or symbol.';
    }
    return null;
  }

  static String? confirmPassword(String? value, String original) {
    if (value == null || value.isEmpty) return 'Confirm your password.';
    if (value != original) return 'Passwords don’t match.';
    return null;
  }

  static String? displayName(String? value) {
    final v = value?.trim() ?? '';
    if (v.isEmpty) return 'Enter your name.';
    if (v.length > displayNameMax) {
      return 'Use $displayNameMax characters or fewer.';
    }
    if (RegExp(r'[\u0000-\u001F\u007F]').hasMatch(v)) {
      return 'Remove unsupported characters.';
    }
    return null;
  }

  /// Turns free typing into the canonical username form (lowercase, no
  /// surrounding whitespace or leading "@").
  static String normalizeUsername(String value) {
    var v = value.trim().toLowerCase();
    if (v.startsWith('@')) v = v.substring(1);
    return v;
  }

  static String? username(String? value) {
    final v = normalizeUsername(value ?? '');
    if (v.isEmpty) return 'Choose a username.';
    if (v.length < usernameMin) return 'Use at least $usernameMin characters.';
    if (v.length > usernameMax) return 'Use $usernameMax characters or fewer.';
    if (!_username.hasMatch(v)) {
      return 'Use letters, numbers, underscores and single dots.';
    }
    if (reservedUsernames.contains(v)) return 'That username is reserved.';
    return null;
  }

  static String? bio(String? value) {
    final v = value?.trim() ?? '';
    if (v.length > bioMax) return 'Keep it to $bioMax characters.';
    return null;
  }

  static String? churchAffiliation(String? value) {
    final v = value?.trim() ?? '';
    if (v.length > churchAffiliationMax) {
      return 'Use $churchAffiliationMax characters or fewer.';
    }
    return null;
  }
}
