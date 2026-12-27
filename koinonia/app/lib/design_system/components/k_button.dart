import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';
import 'k_loading.dart';

enum KButtonVariant {
  /// Filled evergreen — the one main action on a screen.
  primary,

  /// Outlined — alternatives next to a primary action.
  secondary,

  /// Text only — low-emphasis actions ("Skip", "Forgot password?").
  tertiary,

  /// Filled error colour — irreversible actions (delete account).
  destructive,
}

/// The app's button. Handles loading (keeps its size, blocks taps and
/// announces "loading" to screen readers) and full-width layout.
class KButton extends StatelessWidget {
  const KButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.variant = KButtonVariant.primary,
    this.icon,
    this.isLoading = false,
    this.expand = true,
  });

  const KButton.secondary({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.isLoading = false,
    this.expand = true,
  }) : variant = KButtonVariant.secondary;

  const KButton.tertiary({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.isLoading = false,
    this.expand = false,
  }) : variant = KButtonVariant.tertiary;

  const KButton.destructive({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.isLoading = false,
    this.expand = true,
  }) : variant = KButtonVariant.destructive;

  final String label;
  final VoidCallback? onPressed;
  final KButtonVariant variant;
  final Widget? icon;
  final bool isLoading;

  /// Stretch to the available width.
  final bool expand;

  @override
  Widget build(BuildContext context) {
    final scheme = context.colors;
    final effectiveOnPressed = isLoading ? null : onPressed;

    final Color loaderColor = switch (variant) {
      KButtonVariant.primary => scheme.onPrimary,
      KButtonVariant.destructive => scheme.onError,
      _ => scheme.primary,
    };

    final child = AnimatedSwitcher(
      duration: KMotion.fast,
      child: isLoading
          ? KLoadingDots(
              key: const ValueKey('loading'),
              color: loaderColor,
              size: 7,
            )
          : Row(
              key: const ValueKey('label'),
              mainAxisSize: MainAxisSize.min,
              children: [
                if (icon != null) ...[
                  IconTheme.merge(
                    data: const IconThemeData(size: 20),
                    child: icon!,
                  ),
                  const SizedBox(width: KSpace.sm),
                ],
                Flexible(child: Text(label, overflow: TextOverflow.ellipsis)),
              ],
            ),
    );

    // Keep the loading state visually "enabled" so the button doesn't flash
    // grey while waiting.
    ButtonStyle? loadingStyle(Color bg, Color fg) => isLoading
        ? ButtonStyle(
            backgroundColor: WidgetStatePropertyAll(bg),
            foregroundColor: WidgetStatePropertyAll(fg),
          )
        : null;

    final Widget button = switch (variant) {
      KButtonVariant.primary => FilledButton(
          onPressed: effectiveOnPressed,
          style: loadingStyle(scheme.primary, scheme.onPrimary),
          child: child,
        ),
      KButtonVariant.destructive => FilledButton(
          onPressed: effectiveOnPressed,
          style: FilledButton.styleFrom(
            backgroundColor: scheme.error,
            foregroundColor: scheme.onError,
          ).merge(loadingStyle(scheme.error, scheme.onError)),
          child: child,
        ),
      KButtonVariant.secondary => OutlinedButton(
          onPressed: effectiveOnPressed,
          child: child,
        ),
      KButtonVariant.tertiary => TextButton(
          onPressed: effectiveOnPressed,
          child: child,
        ),
    };

    return Semantics(
      button: true,
      enabled: effectiveOnPressed != null,
      label: isLoading ? '$label, loading' : null,
      excludeSemantics: isLoading,
      child: expand ? SizedBox(width: double.infinity, child: button) : button,
    );
  }
}
