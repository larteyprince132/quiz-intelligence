import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/router/routes.dart';
import '../../../core/utils/validators.dart';
import '../../../design_system/design_system.dart';
import '../application/auth_controller.dart';
import 'widgets/auth_widgets.dart';

class ForgotPasswordScreen extends ConsumerStatefulWidget {
  const ForgotPasswordScreen({super.key, this.initialEmail});

  final String? initialEmail;

  @override
  ConsumerState<ForgotPasswordScreen> createState() =>
      _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends ConsumerState<ForgotPasswordScreen> {
  final _form = GlobalKey<FormState>();
  late final _email = TextEditingController(text: widget.initialEmail);
  String? _sentTo;

  @override
  void dispose() {
    _email.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    final email = _email.text.trim();
    final ok = await ref
        .read(authControllerProvider.notifier)
        .sendPasswordReset(email);
    if (ok && mounted) setState(() => _sentTo = email);
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(authControllerProvider);
    final sentTo = _sentTo;
    if (sentTo != null) {
      return Scaffold(
        appBar: AppBar(),
        body: KEmptyState(
          icon: Icons.mark_email_read_outlined,
          title: 'Check your inbox',
          // Deliberately doesn't confirm that the account exists.
          message:
              'If $sentTo has an account, a link to choose a new password is '
              'on its way. It can take a few minutes, and may land in spam.',
          action: KButton(
            label: 'Back to sign in',
            expand: false,
            onPressed: () => context.canPop()
                ? context.pop()
                : context.go(Routes.signIn),
          ),
        ),
      );
    }
    return FormPage(
      title: 'Reset your password',
      subtitle: 'We’ll email you a link to choose a new one.',
      children: [
        ActionError(state),
        Form(
          key: _form,
          child: KTextField(
            label: 'Email',
            controller: _email,
            validator: Validators.email,
            keyboardType: TextInputType.emailAddress,
            textInputAction: TextInputAction.send,
            autofillHints: const [AutofillHints.email],
            autocorrect: false,
            onSubmitted: (_) => _submit(),
          ),
        ),
        const SizedBox(height: KSpace.xxl),
        KButton(
          label: 'Send link',
          isLoading: state.isLoading,
          onPressed: _submit,
        ),
      ],
    );
  }
}
