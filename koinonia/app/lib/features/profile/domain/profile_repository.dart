import 'user_profile.dart';

/// Member profiles. Every method throws an `AppException` on failure.
abstract interface class ProfileRepository {
  /// Emits null once the server confirms no profile exists. While offline
  /// with nothing cached it emits nothing, so an existing member is never
  /// mistaken for a new one.
  Stream<UserProfile?> watchProfile(String uid);

  Stream<ProfileDetails> watchDetails(String uid);

  /// A hint for the form. The claim itself is what guarantees uniqueness.
  Future<bool> isUsernameAvailable(String username);

  /// Creates the profile and claims [username] atomically. Throws
  /// `ValidationException('username-taken')` if someone else has it.
  Future<void> createProfile({
    required String uid,
    required String displayName,
    required String username,
    String? photoUrl,
  });

  Future<void> completeOnboarding(String uid, ProfileVisibility visibility);

  Future<void> updateIdentity(
    String uid, {
    String? displayName,
    ProfileVisibility? visibility,
  });

  /// Claims the new name and releases the old one atomically.
  Future<void> changeUsername(String uid, String newUsername);

  Future<void> saveDetails(String uid, ProfileDetails details);

  /// Uploads a photo and returns its URL, without attaching it to a profile.
  Future<String> uploadPhoto(String uid, PickedPhoto photo);

  /// Points the profile at [photoUrl] (null removes it) and deletes the
  /// previous file.
  Future<void> setPhoto(String uid, String? photoUrl);
}
