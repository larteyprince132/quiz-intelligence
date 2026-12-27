import 'package:cloud_functions/cloud_functions.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/errors/error_mapper.dart';
import '../../../core/firebase/firebase_providers.dart';

/// Server-side account operations.
class AccountRepository {
  AccountRepository(this._functions);

  final FirebaseFunctions _functions;

  /// Permanently deletes the account and everything stored for it. Runs on
  /// the server because clients are not allowed to delete these documents,
  /// and because it must finish even if the app is closed.
  Future<void> deleteAccount() async {
    try {
      await _functions
          .httpsCallable(
            'deleteAccount',
            options: HttpsCallableOptions(timeout: const Duration(minutes: 2)),
          )
          .call<Object?>();
    } on Object catch (e, s) {
      Error.throwWithStackTrace(ErrorMapper.map(e), s);
    }
  }
}

final accountRepositoryProvider = Provider<AccountRepository>(
  (ref) => AccountRepository(ref.watch(firebaseFunctionsProvider)),
);
