import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/router/routes.dart';
import '../../../core/utils/validators.dart';
import '../../../design_system/design_system.dart';
import '../application/auth_controller.dart';
import 'widgets/auth_widgets.dart';

class SignInScreen extends ConsumerStatefulWidget {
  const SignInScreen({super.key});

  @override
  ConsumerState<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends ConsumerState<SignInScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _password = TextEditingController();

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    final ok = await ref
        .read(authControllerProvider.notifier)
        .signIn(_email.text, _password.text);
    // The router moves on by itself once the session changes.
    if (ok) TextInput.finishAutofillContext();
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(authControllerProvider);
    return FormPage(
      title: 'Welcome back',
      subtitle: 'Sign in to pick up where you left off.',
      children: [
        ActionError(state),
        Form(
          key: _form,
          child: AutofillGroup(
            child: Column(
              children: [
                KTextField(
                  label: 'Email',
                  controller: _email,
                  validator: Validators.email,
                  keyboardType: TextInputType.emailAddress,
                  textInputAction: TextInputAction.next,
                  autofillHints: const [AutofillHints.email],
                  autocorrect: false,
                ),
                const SizedBox(height: KSpace.lg),
                KTextField(
                  label: 'Password',
                  controller: _password,
                  validator: Validators.passwordPresent,
                  isPassword: true,
                  textInputAction: TextInputAction.done,
                  autofillHints: const [AutofillHints.password],
                  onSubmitted: (_) => _submit(),
                ),
              ],
            ),
          ),
        ),
        Align(
          alignment: Alignment.centerRight,
          child: KButton.tertiary(
            label: 'Forgot password?',
            onPressed: () =>
                context.push(Routes.forgotPassword, extra: _email.text.trim()),
          ),
        ),
        const SizedBox(height: KSpace.md),
        KButton(
          label: 'Sign in',
          isLoading: state.isLoading,
          onPressed: _submit,
        ),
        const OrDivider(),
        const GoogleButton(),
      ],
    );
  }
}
