import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../../../core/state/action_controller.dart';
import '../../../../design_system/design_system.dart';
import '../../application/auth_controller.dart';

/// Common layout for form pages: serif title, short explanation, content.
class FormPage extends StatelessWidget {
  const FormPage({
    super.key,
    required this.title,
    required this.children,
    this.subtitle,
    this.actions,
    this.showAppBar = true,
  });

  final String title;
  final String? subtitle;
  final List<Widget> children;
  final List<Widget>? actions;
  final bool showAppBar;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: showAppBar ? AppBar(actions: actions) : null,
    body: SafeArea(
      child: SingleChildScrollView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: const EdgeInsets.fromLTRB(
          KSpace.page,
          KSpace.sm,
          KSpace.page,
          KSpace.x3,
        ),
        child: KContentWidth(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Semantics(
                header: true,
                child: Text(title, style: context.text.displaySmall),
              ),
              if (subtitle != null) ...[
                const SizedBox(height: KSpace.sm),
                Text(
                  subtitle!,
                  style: context.text.bodyLarge?.copyWith(
                    color: context.palette.inkMuted,
                  ),
                ),
              ],
              const SizedBox(height: KSpace.x3),
              ...children,
            ],
          ),
        ),
      ),
    ),
  );
}

/// Error banner that takes no space when there is nothing to say.
class ActionError extends StatelessWidget {
  const ActionError(this.state, {super.key});

  final AsyncValue<void> state;

  @override
  Widget build(BuildContext context) {
    final message = state.errorMessage;
    return AnimatedSize(
      duration: KMotion.medium,
      curve: KMotion.standard,
      alignment: Alignment.topCenter,
      child: message == null
          ? const SizedBox(width: double.infinity)
          : Padding(
              padding: const EdgeInsets.only(bottom: KSpace.lg),
              child: KInlineError(message: message),
            ),
    );
  }
}

class OrDivider extends StatelessWidget {
  const OrDivider({super.key});

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: KSpace.xl),
    child: Row(
      children: [
        const Expanded(child: Divider()),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: KSpace.lg),
          child: Text('or', style: context.text.bodySmall),
        ),
        const Expanded(child: Divider()),
      ],
    ),
  );
}

class GoogleButton extends ConsumerWidget {
  const GoogleButton({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final busy = ref.watch(authControllerProvider).isLoading;
    return KButton.secondary(
      label: 'Continue with Google',
      icon: Image.asset(
        'assets/images/google_g.png',
        width: 20,
        height: 20,
        excludeFromSemantics: true,
      ),
      onPressed: busy
          ? null
          : ref.read(authControllerProvider.notifier).signInWithGoogle,
    );
  }
}
