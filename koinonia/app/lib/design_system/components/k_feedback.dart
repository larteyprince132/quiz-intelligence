import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';
import 'k_button.dart';

/// Shown when a list or section has nothing in it yet.
class KEmptyState extends StatelessWidget {
  const KEmptyState({
    super.key,
    required this.icon,
    required this.title,
    required this.message,
    this.action,
  });

  final IconData icon;
  final String title;
  final String message;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(KSpace.x3),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 76,
            height: 76,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: context.palette.goldMist,
            ),
            child: Icon(icon, size: 32, color: context.palette.goldInk),
          ),
          const SizedBox(height: KSpace.xl),
          Text(
            title,
            textAlign: TextAlign.center,
            style: context.text.headlineSmall,
          ),
          const SizedBox(height: KSpace.sm),
          Text(
            message,
            textAlign: TextAlign.center,
            style: context.text.bodyMedium?.copyWith(
              color: context.palette.inkMuted,
            ),
          ),
          if (action != null) ...[const SizedBox(height: KSpace.xxl), action!],
        ],
      ),
    ),
  );
}

/// Something failed to load. Always offers a retry.
class KErrorState extends StatelessWidget {
  const KErrorState({super.key, required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => KEmptyState(
    icon: Icons.cloud_off_rounded,
    title: 'We couldn’t load this',
    message: message,
    action: KButton.secondary(
      label: 'Try again',
      onPressed: onRetry,
      expand: false,
    ),
  );
}

/// Inline error for forms. Announced to screen readers when it appears.
class KInlineError extends StatelessWidget {
  const KInlineError({super.key, required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Semantics(
    liveRegion: true,
    child: Container(
      width: double.infinity,
      padding: const EdgeInsets.all(KSpace.md),
      decoration: BoxDecoration(
        color: context.colors.errorContainer,
        borderRadius: KRadius.mdAll,
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            Icons.error_outline_rounded,
            size: 20,
            color: context.colors.onErrorContainer,
          ),
          const SizedBox(width: KSpace.sm),
          Expanded(
            child: Text(
              message,
              style: context.text.bodyMedium?.copyWith(
                color: context.colors.onErrorContainer,
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

/// Brief confirmation or failure message at the bottom of the screen.
void showKToast(BuildContext context, String message, {bool isError = false}) {
  final messenger = ScaffoldMessenger.of(context);
  final scheme = context.colors;
  messenger
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        backgroundColor: isError ? scheme.errorContainer : null,
        content: Text(
          message,
          style: isError
              ? context.text.bodyMedium?.copyWith(
                  color: scheme.onErrorContainer,
                )
              : null,
        ),
      ),
    );
}

/// Asks the user to confirm. Resolves to `false` when dismissed.
Future<bool> showKConfirmDialog(
  BuildContext context, {
  required String title,
  required String message,
  required String confirmLabel,
  bool destructive = false,
}) async {
  final result = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(message),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: const Text('Cancel'),
        ),
        TextButton(
          onPressed: () => Navigator.of(context).pop(true),
          style: destructive
              ? TextButton.styleFrom(foregroundColor: context.colors.error)
              : null,
          child: Text(confirmLabel),
        ),
      ],
    ),
  );
  return result ?? false;
}

/// Standard modal sheet with a serif title.
Future<T?> showKBottomSheet<T>(
  BuildContext context, {
  required String title,
  required WidgetBuilder builder,
}) => showModalBottomSheet<T>(
  context: context,
  isScrollControlled: true,
  useSafeArea: true,
  constraints: const BoxConstraints(maxWidth: KSpace.maxContentWidth),
  builder: (context) => Padding(
    padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(
            KSpace.page,
            0,
            KSpace.page,
            KSpace.md,
          ),
          child: Text(title, style: context.text.headlineSmall),
        ),
        Flexible(child: builder(context)),
      ],
    ),
  ),
);
