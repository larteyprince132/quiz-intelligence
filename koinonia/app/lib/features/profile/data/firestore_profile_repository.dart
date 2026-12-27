import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_storage/firebase_storage.dart';
import 'package:flutter/foundation.dart';

import '../../../core/errors/app_exception.dart';
import '../../../core/errors/error_mapper.dart';
import '../../../core/utils/validators.dart';
import '../../bible/domain/translation.dart';
import '../domain/profile_repository.dart';
import '../domain/user_profile.dart';

/// Firestore + Storage implementation. See docs/DATABASE_SCHEMA.md for the
/// documents and firebase/firestore.rules for what the server enforces.
class FirestoreProfileRepository implements ProfileRepository {
  FirestoreProfileRepository(this._db, this._storage);

  final FirebaseFirestore _db;
  final FirebaseStorage _storage;

  DocumentReference<Map<String, dynamic>> _user(String uid) => _db.collection('users').doc(uid);
  DocumentReference<Map<String, dynamic>> _details(String uid) =>
      _user(uid).collection('profile').doc('details');
  DocumentReference<Map<String, dynamic>> _username(String name) =>
      _db.collection('usernames').doc(name);

  @override
  Stream<UserProfile?> watchProfile(String uid) => _user(uid)
      // Metadata changes matter here: "missing from cache" followed by
      // "missing on the server" differ only in metadata.
      .snapshots(includeMetadataChanges: true)
      .where((s) => s.exists || !s.metadata.isFromCache)
      .map((s) => s.exists ? profileFromMap(uid, s.data()!) : null)
      .distinct()
      .handleError(_rethrowMapped);

  @override
  Stream<ProfileDetails> watchDetails(String uid) => _details(uid)
      .snapshots()
      .map((s) => detailsFromMap(s.data() ?? const {}))
      .distinct()
      .handleError(_rethrowMapped);

  @override
  Future<bool> isUsernameAvailable(String username) => _guard(() async {
    final doc = await _username(
      Validators.normalizeUsername(username),
    ).get(const GetOptions(source: Source.server));
    return !doc.exists;
  });

  @override
  Future<void> createProfile({
    required String uid,
    required String displayName,
    required String username,
    String? photoUrl,
  }) => _guard(() async {
    final name = _validUsername(username);
    await _db.runTransaction((tx) async {
      final claim = await tx.get(_username(name));
      if (claim.exists) throw _usernameTaken;
      final now = FieldValue.serverTimestamp();
      tx
        ..set(_username(name), {'uid': uid, 'createdAt': now})
        ..set(_user(uid), {
          'displayName': displayName.trim(),
          'username': name,
          'photoUrl': photoUrl,
          'visibility': ProfileVisibility.private.name,
          'onboardingCompleted': false,
          'createdAt': now,
          'updatedAt': now,
          'usernameChangedAt': null,
        });
    });
  });

  @override
  Future<void> completeOnboarding(String uid, ProfileVisibility visibility) =>
      _guardWrite(
        () => _user(uid).update({
          'onboardingCompleted': true,
          'visibility': visibility.name,
          'updatedAt': FieldValue.serverTimestamp(),
        }),
      );

  @override
  Future<void> updateIdentity(
    String uid, {
    String? displayName,
    ProfileVisibility? visibility,
  }) => _guardWrite(
    () => _user(uid).update({
      'displayName': ?displayName?.trim(),
      'visibility': ?visibility?.name,
      'updatedAt': FieldValue.serverTimestamp(),
    }),
  );

  @override
  Future<void> changeUsername(String uid, String newUsername) =>
      _guard(() async {
        final next = _validUsername(newUsername);
        await _db.runTransaction((tx) async {
          final user = await tx.get(_user(uid));
          final claim = await tx.get(_username(next));
          if (!user.exists) {
            throw const ValidationException(
              'no-profile',
              'Finish setting up your profile first.',
            );
          }
          final current = profileFromMap(uid, user.data()!);
          if (current.username == next) return;
          if (claim.exists) throw _usernameTaken;
          if (current.usernameLockedUntil(DateTime.now()) != null) {
            throw const ValidationException(
              'username-cooldown',
              'You can change your username once every 30 days.',
            );
          }
          final now = FieldValue.serverTimestamp();
          tx
            ..delete(_username(current.username))
            ..set(_username(next), {'uid': uid, 'createdAt': now})
            ..update(_user(uid), {
              'username': next,
              'usernameChangedAt': now,
              'updatedAt': now,
            });
        });
      });

  @override
  Future<void> saveDetails(String uid, ProfileDetails details) => _guardWrite(
    () => _details(uid).set({
      ...detailsToMap(details),
      'updatedAt': FieldValue.serverTimestamp(),
    }),
  );

  @override
  Future<String> uploadPhoto(String uid, PickedPhoto photo) => _guard(() async {
    if (photo.bytes.length >= PickedPhoto.maxBytes) {
      throw const ValidationException(
        'photo-too-large',
        'That photo is too large. Choose one under 5 MB.',
      );
    }
    final ext = photo.contentType.split('/').last;
    final ref = _storage.ref(
      'users/$uid/avatar/${DateTime.now().millisecondsSinceEpoch}.$ext',
    );
    await ref.putData(
      photo.bytes,
      SettableMetadata(
        contentType: photo.contentType,
        // File names are unique per upload, so they can be cached for good.
        cacheControl: 'private, max-age=31536000, immutable',
      ),
    );
    return ref.getDownloadURL();
  });

  @override
  Future<void> setPhoto(String uid, String? photoUrl) => _guard(() async {
    final before = (await _user(uid).get()).data()?['photoUrl'] as String?;
    await _user(uid).update({
      'photoUrl': photoUrl,
      'updatedAt': FieldValue.serverTimestamp(),
    });
    if (before != null && before != photoUrl) await _deleteOwnFile(uid, before);
  });

  /// Best effort: a leftover file is swept up by account deletion.
  Future<void> _deleteOwnFile(String uid, String url) async {
    try {
      final ref = _storage.refFromURL(url);
      // Google profile photos live elsewhere; only delete our own uploads.
      if (ref.fullPath.startsWith('users/$uid/avatar/')) await ref.delete();
    } on Object catch (e) {
      debugPrint('Old avatar not deleted: $e');
    }
  }

  // ── Serialization ────────────────────────────────────────────────────────

  @visibleForTesting
  static UserProfile profileFromMap(String uid, Map<String, dynamic> m) => UserProfile(
    uid: uid,
    displayName: m['displayName'] as String? ?? '',
    username: m['username'] as String? ?? '',
    photoUrl: m['photoUrl'] as String?,
    visibility: ProfileVisibility.parse(m['visibility']),
    onboardingCompleted: m['onboardingCompleted'] as bool? ?? false,
    createdAt: (m['createdAt'] as Timestamp?)?.toDate(),
    usernameChangedAt: (m['usernameChangedAt'] as Timestamp?)?.toDate(),
  );

  @visibleForTesting
  static ProfileDetails detailsFromMap(Map<String, dynamic> m) => ProfileDetails(
    bio: m['bio'] as String? ?? '',
    countryCode: m['countryCode'] as String?,
    churchAffiliation: m['churchAffiliation'] as String? ?? '',
    translation: Translation.tryParse(m['translation']),
    // Unknown interests come from a newer app version: skip, don't crash.
    interests: {
      for (final id in m['interests'] as List<dynamic>? ?? const [])
        ?Interest.tryParse(id),
    },
  );

  @visibleForTesting
  static Map<String, dynamic> detailsToMap(ProfileDetails d) => {
    'bio': d.bio.trim(),
    'countryCode': d.countryCode,
    'churchAffiliation': d.churchAffiliation.trim(),
    'translation': d.translation?.name,
    'interests': [
      for (final i in Interest.values)
        if (d.interests.contains(i)) i.name,
    ],
  };

  // ── Helpers ──────────────────────────────────────────────────────────────

  static const _usernameTaken = ValidationException(
    'username-taken',
    'That username is taken. Try another.',
  );

  static String _validUsername(String value) {
    final error = Validators.username(value);
    if (error != null) throw ValidationException('invalid-username', error);
    return Validators.normalizeUsername(value);
  }

  static Never _rethrowMapped(Object e, StackTrace s) =>
      Error.throwWithStackTrace(ErrorMapper.map(e), s);

  /// For plain writes. Offline, Firestore queues the write and its future only
  /// completes after reconnecting, so stop waiting and say what happened.
  Future<void> _guardWrite(Future<void> Function() write) => _guard(
    () => write().timeout(
      const Duration(seconds: 12),
      onTimeout: () => throw const NetworkException(
        'write-queued',
        'You’re offline. We’ll save this as soon as you reconnect.',
      ),
    ),
  );

  Future<T> _guard<T>(Future<T> Function() action) async {
    try {
      return await action();
    } on Object catch (e, s) {
      _rethrowMapped(e, s);
    }
  }
}
