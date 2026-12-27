import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../../design_system/design_system.dart';
import '../application/auth_controller.dart';
import '../application/auth_providers.dart';
import 'widgets/auth_widgets.dart';

/// Waits for the member to open the link in their email. Checks again
/// whenever they return to the app, so usually no tap is needed.
class VerifyEmailScreen extends ConsumerStatefulWidget {
  const VerifyEmailScreen({super.key});

  @override
  ConsumerState<VerifyEmailScreen> createState() => _VerifyEmailScreenState();
}

class _VerifyEmailScreenState extends ConsumerState<VerifyEmailScreen> {
  static const _resendDelay = 60;

  late final AppLifecycleListener _lifecycle;
  Timer? _ticker;
  int _secondsLeft = 0;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onResume: _checkQuietly);
    // Registration has just sent the first email.
    _secondsLeft = _resendDelay;
    _startTicker();
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _ticker?.cancel();
    super.dispose();
  }

  void _startTicker() {
    _ticker?.cancel();
    _ticker = Timer.periodic(const Duration(seconds: 1), (t) {
      setState(() => _secondsLeft--);
      if (_secondsLeft <= 0) t.cancel();
    });
  }

  Future<void> _checkQuietly() =>
      ref.read(authControllerProvider.notifier).checkVerified();

  Future<void> _check() async {
    final controller = ref.read(authControllerProvider.notifier);
    final verified = await controller.checkVerified();
    if (!mounted || verified) return;
    if (!ref.read(authControllerProvider).hasError) {
      showKToast(context, 'Not verified yet. Open the link in your email.');
    }
  }

  Future<void> _resend() async {
    final ok = await ref
        .read(authControllerProvider.notifier)
        .resendVerification();
    if (!ok || !mounted) return;
    showKToast(context, 'We’ve sent another email.');
    setState(() => _secondsLeft = _resendDelay);
    _startTicker();
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(authControllerProvider);
    final email = ref.watch(authUserProvider).value?.email ?? 'your inbox';
    final waiting = _secondsLeft > 0;
    return FormPage(
      title: 'Check your email',
      subtitle:
          'We sent a link to $email. Open it to confirm the address is '
          'yours, then come back here.',
      showAppBar: false,
      children: [
        ActionError(state),
        KButton(
          label: 'I’ve confirmed it',
          isLoading: state.isLoading,
          onPressed: _check,
        ),
        const SizedBox(height: KSpace.md),
        KButton.secondary(
          label: waiting ? 'Resend in $_secondsLeft s' : 'Resend email',
          onPressed: waiting || state.isLoading ? null : _resend,
        ),
        const SizedBox(height: KSpace.xxl),
        Text(
          'Nothing there? Check spam, or start again with another address.',
          textAlign: TextAlign.center,
          style: context.text.bodySmall,
        ),
        Center(
          child: KButton.tertiary(
            label: 'Use a different account',
            onPressed: ref.read(authControllerProvider.notifier).signOut,
          ),
        ),
      ],
    );
  }
}
