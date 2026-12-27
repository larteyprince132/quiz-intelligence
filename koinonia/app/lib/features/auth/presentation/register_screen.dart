import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/utils/validators.dart';
import '../../../design_system/design_system.dart';
import '../application/auth_controller.dart';
import 'widgets/auth_widgets.dart';

/// Name, email and password. Username and photo come right after the email is
/// verified: claiming a name needs a verified account, so names can't be
/// squatted with throwaway addresses.
class RegisterScreen extends ConsumerStatefulWidget {
  const RegisterScreen({super.key});

  @override
  ConsumerState<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends ConsumerState<RegisterScreen> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    final ok = await ref
        .read(authControllerProvider.notifier)
        .register(_name.text, _email.text, _password.text);
    if (ok) TextInput.finishAutofillContext();
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(authControllerProvider);
    return FormPage(
      title: 'Create your account',
      subtitle: 'It takes about a minute.',
      children: [
        ActionError(state),
        Form(
          key: _form,
          child: AutofillGroup(
            child: Column(
              children: [
                KTextField(
                  label: 'Full name',
                  controller: _name,
                  validator: Validators.displayName,
                  textInputAction: TextInputAction.next,
                  textCapitalization: TextCapitalization.words,
                  autofillHints: const [AutofillHints.name],
                ),
                const SizedBox(height: KSpace.lg),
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
                  validator: Validators.newPassword,
                  isPassword: true,
                  helper: 'At least 8 characters, with a number or symbol.',
                  textInputAction: TextInputAction.done,
                  autofillHints: const [AutofillHints.newPassword],
                  onSubmitted: (_) => _submit(),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: KSpace.xxl),
        KButton(
          label: 'Create account',
          isLoading: state.isLoading,
          onPressed: _submit,
        ),
        const OrDivider(),
        const GoogleButton(),
      ],
    );
  }
}
