import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../design_system/design_system.dart';
import '../auth/application/auth_controller.dart';
import '../auth/application/auth_providers.dart';
import '../profile/application/profile_providers.dart';
import 'session.dart';

/// Shown while the session loads. Admits it after a while if the network
/// seems to be the problem, rather than spinning forever.
class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen> {
  bool _slow = false;
  late final Timer _timer = Timer(
    const Duration(seconds: 8),
    () => setState(() => _slow = true),
  );

  @override
  void initState() {
    super.initState();
    _timer; // start
  }

  @override
  void dispose() {
    _timer.cancel();
    super.dispose();
  }

  void _retry() {
    ref
      ..invalidate(authUserProvider)
      ..invalidate(myProfileProvider);
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionProvider);
    final signedIn = ref.watch(currentUidProvider) != null;
    final message = switch (session) {
      SessionFailed(:final message) => message,
      _ when _slow => 'This is taking longer than usual. Are you online?',
      _ => null,
    };
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(KSpace.x3),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const KWordmark(size: 44),
                const SizedBox(height: KSpace.lg),
                const KGoldRule(),
                const SizedBox(height: KSpace.x3),
                if (message == null)
                  const KLoadingDots()
                else ...[
                  Text(message, textAlign: TextAlign.center),
                  const SizedBox(height: KSpace.lg),
                  KButton.secondary(
                    label: 'Try again',
                    expand: false,
                    onPressed: _retry,
                  ),
                  if (signedIn)
                    KButton.tertiary(
                      label: 'Sign out',
                      onPressed: ref
                          .read(authControllerProvider.notifier)
                          .signOut,
                    ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
