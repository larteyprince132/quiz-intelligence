import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/firebase/firebase_providers.dart';
import '../data/firebase_auth_repository.dart';
import '../data/google_auth_client.dart';
import '../domain/auth_repository.dart';
import '../domain/auth_user.dart';

final googleAuthClientProvider = Provider<GoogleAuthClient>(
  (ref) => GoogleAuthClient(),
);

final authRepositoryProvider = Provider<AuthRepository>(
  (ref) => FirebaseAuthRepository(
    ref.watch(firebaseAuthProvider),
    ref.watch(googleAuthClientProvider),
  ),
);

/// The current account; `null` when signed out.
final authUserProvider = StreamProvider<AuthUser?>(
  (ref) => ref.watch(authRepositoryProvider).watchUser(),
);
