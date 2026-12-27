import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/state/action_controller.dart';
import '../../auth/application/auth_providers.dart';
import '../data/account_repository.dart';

/// Password changes and account deletion. Both confirm identity first.
class AccountController extends ActionController {
  Future<bool> changePassword({
    required String current,
    required String next,
  }) => run(() async {
    final auth = ref.read(authRepositoryProvider);
    await auth.reauthenticate(password: current);
    await auth.updatePassword(next);
  });

  Future<bool> deleteAccount({String? password}) => run(() async {
    final auth = ref.read(authRepositoryProvider);
    final account = ref.read(accountRepositoryProvider);
    await auth.reauthenticate(password: password);
    await account.deleteAccount();
    // The account no longer exists; clear the local session too.
    await auth.signOut();
  });
}

final accountControllerProvider =
    NotifierProvider.autoDispose<AccountController, AsyncValue<void>>(
      AccountController.new,
    );
