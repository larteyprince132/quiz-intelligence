import 'package:flutter/foundation.dart';

import '../../bible/domain/translation.dart';

/// Who may read a member's [ProfileDetails].
///
/// The identity card ([UserProfile]) is always visible to signed-in members,
/// because messages, comments and search need a name and photo.
enum ProfileVisibility {
  public,

  /// Reserved: enforced as "only me" until friendships ship in Phase 3, so
  /// the app does not offer it yet.
  friends,
  private;

  static ProfileVisibility parse(Object? value) => values.firstWhere(
    (v) => v.name == value,
    orElse: () => ProfileVisibility.private, // fail closed
  );
}

/// Topics a member cares about. Names are stored in Firestore and checked by
/// security rules: never rename one, only add.
enum Interest {
  bibleStudy('Bible study'),
  prayer('Prayer'),
  worship('Worship'),
  evangelism('Evangelism'),
  leadership('Christian leadership'),
  marriage('Marriage & relationships'),
  youth('Youth fellowship'),
  theology('Theology'),
  personalDevelopment('Personal development'),
  missions('Missions'),
  apologetics('Apologetics'),
  family('Family & parenting');

  const Interest(this.label);

  final String label;

  static Interest? tryParse(Object? id) {
    for (final i in values) {
      if (i.name == id) return i;
    }
    return null;
  }
}

/// Public identity card: `users/{uid}`.
@immutable
class UserProfile {
  const UserProfile({
    required this.uid,
    required this.displayName,
    required this.username,
    required this.visibility,
    required this.onboardingCompleted,
    this.photoUrl,
    this.createdAt,
    this.usernameChangedAt,
  });

  /// How long a member waits between username changes. Enforced in
  /// firestore.rules; mirrored here to explain it in the UI.
  static const usernameCooldown = Duration(days: 30);

  final String uid;
  final String displayName;
  final String username;
  final String? photoUrl;
  final ProfileVisibility visibility;
  final bool onboardingCompleted;
  final DateTime? createdAt;

  /// Null until the first change, which is therefore always allowed.
  final DateTime? usernameChangedAt;

  /// When the username may next change, or null if it can change now.
  DateTime? usernameLockedUntil(DateTime now) {
    final changed = usernameChangedAt;
    if (changed == null) return null;
    final until = changed.add(usernameCooldown);
    return until.isAfter(now) ? until : null;
  }

  @override
  bool operator ==(Object other) =>
      other is UserProfile &&
      other.uid == uid &&
      other.displayName == displayName &&
      other.username == username &&
      other.photoUrl == photoUrl &&
      other.visibility == visibility &&
      other.onboardingCompleted == onboardingCompleted &&
      other.createdAt == createdAt &&
      other.usernameChangedAt == usernameChangedAt;

  @override
  int get hashCode => Object.hash(
    uid,
    displayName,
    username,
    photoUrl,
    visibility,
    onboardingCompleted,
    createdAt,
    usernameChangedAt,
  );
}

/// Optional personal details: `users/{uid}/profile/details`.
/// Stored apart from [UserProfile] because Firestore permissions apply to
/// whole documents and these are private by default.
@immutable
class ProfileDetails {
  const ProfileDetails({
    this.bio = '',
    this.countryCode,
    this.churchAffiliation = '',
    this.translation,
    this.interests = const {},
  });

  final String bio;

  /// ISO 3166-1 alpha-2.
  final String? countryCode;

  /// Free text for now; links to a church entity in Phase 4.
  final String churchAffiliation;
  final Translation? translation;
  final Set<Interest> interests;

  bool get isEmpty =>
      bio.isEmpty &&
      countryCode == null &&
      churchAffiliation.isEmpty &&
      translation == null &&
      interests.isEmpty;

  ProfileDetails copyWith({
    String? bio,
    String? Function()? countryCode,
    String? churchAffiliation,
    Translation? Function()? translation,
    Set<Interest>? interests,
  }) => ProfileDetails(
    bio: bio ?? this.bio,
    countryCode: countryCode == null ? this.countryCode : countryCode(),
    churchAffiliation: churchAffiliation ?? this.churchAffiliation,
    translation: translation == null ? this.translation : translation(),
    interests: interests ?? this.interests,
  );

  @override
  bool operator ==(Object other) =>
      other is ProfileDetails &&
      other.bio == bio &&
      other.countryCode == countryCode &&
      other.churchAffiliation == churchAffiliation &&
      other.translation == translation &&
      setEquals(other.interests, interests);

  @override
  int get hashCode => Object.hash(
    bio,
    countryCode,
    churchAffiliation,
    translation,
    Object.hashAllUnordered(interests),
  );
}

/// A photo chosen on the device, ready to upload.
@immutable
class PickedPhoto {
  const PickedPhoto({required this.bytes, required this.contentType});

  final Uint8List bytes;
  final String contentType;

  /// Mirrors the limit in storage.rules.
  static const maxBytes = 5 * 1024 * 1024;

  /// Identifies the format from the file's first bytes. File names and
  /// platform-reported types are not trustworthy. Null if unsupported.
  static String? sniffContentType(Uint8List b) {
    bool at(int offset, List<int> magic) =>
        b.length >= offset + magic.length &&
        listEquals(b.sublist(offset, offset + magic.length), magic);
    if (at(0, const [0xFF, 0xD8, 0xFF])) return 'image/jpeg';
    if (at(0, const [0x89, 0x50, 0x4E, 0x47])) return 'image/png';
    if (at(0, 'RIFF'.codeUnits) && at(8, 'WEBP'.codeUnits)) return 'image/webp';
    return null;
  }
}
