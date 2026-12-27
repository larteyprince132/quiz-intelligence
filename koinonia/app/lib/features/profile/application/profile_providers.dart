import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/errors/app_exception.dart';
import '../../../core/firebase/firebase_providers.dart';
import '../../../core/state/action_controller.dart';
import '../../auth/application/auth_providers.dart';
import '../data/firestore_profile_repository.dart';
import '../domain/profile_repository.dart';
import '../domain/user_profile.dart';

final profileRepositoryProvider = Provider<ProfileRepository>(
  (ref) => FirestoreProfileRepository(
    ref.watch(firestoreProvider),
    ref.watch(firebaseStorageProvider),
  ),
);

/// UID of the signed-in account. Selecting only the UID keeps the profile
/// listeners alive when other account fields change.
final currentUidProvider = Provider<String?>(
  (ref) => ref.watch(authUserProvider.select((u) => u.value?.uid)),
);

/// The signed-in member's identity card; null when it doesn't exist yet.
final myProfileProvider = StreamProvider<UserProfile?>((ref) {
  final uid = ref.watch(currentUidProvider);
  if (uid == null) return Stream.value(null);
  return ref.watch(profileRepositoryProvider).watchProfile(uid);
});

final myDetailsProvider = StreamProvider.autoDispose<ProfileDetails>((ref) {
  final uid = ref.watch(currentUidProvider);
  if (uid == null) return Stream.value(const ProfileDetails());
  return ref.watch(profileRepositoryProvider).watchDetails(uid);
});

/// Live "is this username free?" check, debounced so typing doesn't cost a
/// read per keystroke. Pass a normalized, valid username.
final usernameAvailableProvider = FutureProvider.autoDispose
    .family<bool, String>((ref, username) async {
      var disposed = false;
      ref.onDispose(() => disposed = true);
      await Future<void>.delayed(const Duration(milliseconds: 450));
      if (disposed) throw const _Superseded();
      return ref.read(profileRepositoryProvider).isUsernameAvailable(username);
    }, retry: (_, _) => null);

/// The user kept typing, so the check was abandoned. Never shown.
class _Superseded implements Exception {
  const _Superseded();
}

/// Writes to the signed-in member's own profile.
class ProfileController extends ActionController {
  ProfileRepository get _repo => ref.read(profileRepositoryProvider);

  String get _uid {
    final uid = ref.read(currentUidProvider);
    if (uid == null) {
      throw const AuthException('signed-out', 'Please sign in again.');
    }
    return uid;
  }

  Future<bool> createProfile({
    required String displayName,
    required String username,
    PickedPhoto? photo,
    String? existingPhotoUrl,
  }) => run(() async {
    final url = photo == null
        ? existingPhotoUrl
        : await _repo.uploadPhoto(_uid, photo);
    await _repo.createProfile(
      uid: _uid,
      displayName: displayName,
      username: username,
      photoUrl: url,
    );
  });

  Future<bool> saveDetails(ProfileDetails details) =>
      run(() => _repo.saveDetails(_uid, details));

  Future<bool> completeOnboarding(
    ProfileDetails details,
    ProfileVisibility visibility,
  ) => run(() async {
    if (!details.isEmpty) await _repo.saveDetails(_uid, details);
    await _repo.completeOnboarding(_uid, visibility);
  });

  /// Saves the edit form, writing only what changed.
  Future<bool> saveEdits({
    required UserProfile before,
    required ProfileDetails detailsBefore,
    required String displayName,
    required String username,
    required ProfileDetails details,
  }) => run(() async {
    // Username first: it is the only step likely to be refused, and nothing
    // else should be saved if it is.
    if (username != before.username) await _repo.changeUsername(_uid, username);
    if (displayName.trim() != before.displayName) {
      await _repo.updateIdentity(_uid, displayName: displayName);
    }
    if (details != detailsBefore) await _repo.saveDetails(_uid, details);
  });

  Future<bool> setVisibility(ProfileVisibility visibility) =>
      run(() => _repo.updateIdentity(_uid, visibility: visibility));

  /// Null removes the photo.
  Future<bool> changePhoto(PickedPhoto? photo) => run(() async {
    final url = photo == null ? null : await _repo.uploadPhoto(_uid, photo);
    await _repo.setPhoto(_uid, url);
  });
}

final profileControllerProvider =
    NotifierProvider.autoDispose<ProfileController, AsyncValue<void>>(
      ProfileController.new,
    );
