import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../errors/app_exception.dart';
import '../errors/error_mapper.dart';
import '../services/telemetry.dart';

/// Base for screens that submit something: tracks loading and the error to
/// display, ignores double taps, and logs only unexpected failures.
abstract class ActionController extends Notifier<AsyncValue<void>> {
  @override
  AsyncValue<void> build() => const AsyncData(null);

  /// Runs [action]; returns whether it succeeded.
  Future<bool> run(Future<void> Function() action) async {
    if (state.isLoading) return false;
    state = const AsyncLoading();
    try {
      await action();
      if (ref.mounted) state = const AsyncData(null);
      return true;
    } on Object catch (error, stack) {
      final mapped = ErrorMapper.map(error);
      if (!ref.mounted) return false;
      if (mapped is UnknownException) {
        ref
            .read(telemetryProvider)
            .recordError(mapped.cause ?? mapped, stack, reason: '$runtimeType');
      }
      state = AsyncError(mapped, stack);
      return false;
    }
  }

  void clearError() {
    if (state.hasError) state = const AsyncData(null);
  }
}

extension AsyncActionX on AsyncValue<void> {
  /// The message to show, or null. Cancellations are not errors to the user.
  String? get errorMessage {
    final e = error;
    if (e == null || isLoading) return null;
    if (e is AuthException && e.isCancelled) return null;
    return ErrorMapper.map(e).message;
  }
}
