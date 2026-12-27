import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/state/action_controller.dart';
import '../domain/auth_repository.dart';
import 'auth_providers.dart';

/// Drives the sign-in, registration, reset and verification screens. Each
/// screen gets a fresh instance (auto-dispose), so errors never leak between
/// them.
class AuthController extends ActionController {
  AuthRepository get _repo => ref.read(authRepositoryProvider);

  Future<bool> signIn(String email, String password) =>
      run(() => _repo.signInWithEmail(email: email, password: password));

  Future<bool> register(String name, String email, String password) =>
      run(() => _repo.register(name: name, email: email, password: password));

  Future<bool> signInWithGoogle() => run(_repo.signInWithGoogle);

  Future<bool> sendPasswordReset(String email) =>
      run(() => _repo.sendPasswordReset(email));

  Future<bool> resendVerification() => run(_repo.sendVerificationEmail);

  /// Returns true only when the address is now verified.
  Future<bool> checkVerified() async {
    var verified = false;
    await run(() async => verified = await _repo.refreshEmailVerified());
    return verified;
  }

  Future<bool> signOut() => run(_repo.signOut);
}

final authControllerProvider =
    NotifierProvider.autoDispose<AuthController, AsyncValue<void>>(
      AuthController.new,
    );
