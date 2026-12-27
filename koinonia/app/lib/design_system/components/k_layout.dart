import 'package:material_ui/material_ui.dart';

import '../../core/config/brand.dart';
import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';

/// Keeps content at a comfortable reading width on tablets and the web.
class KContentWidth extends StatelessWidget {
  const KContentWidth({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.topCenter,
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: KSpace.maxContentWidth),
      child: child,
    ),
  );
}

/// The brand ornament: a hairline, a small lozenge, a hairline. Borrowed from
/// the section breaks of old printed books; the only decoration we allow.
class KGoldRule extends StatelessWidget {
  const KGoldRule({super.key, this.width = 96, this.color});

  final double width;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final gold = color ?? context.palette.gold;
    final line = Expanded(
      child: Container(height: 1, color: gold.withValues(alpha: 0.55)),
    );
    return ExcludeSemantics(
      child: SizedBox(
        width: width,
        child: Row(
          children: [
            line,
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: KSpace.sm),
              child: Transform.rotate(
                angle: 0.785398, // 45°
                child: Container(width: 5, height: 5, color: gold),
              ),
            ),
            line,
          ],
        ),
      ),
    );
  }
}

/// The product name set as a wordmark.
class KWordmark extends StatelessWidget {
  const KWordmark({super.key, this.size = 34, this.color});

  final double size;
  final Color? color;

  @override
  Widget build(BuildContext context) => Text(
    Brand.name,
    style: context.textStyles.brandWordmark.copyWith(
      fontSize: size,
      color: color,
    ),
  );
}

/// Section title with an optional trailing action.
class KSectionHeader extends StatelessWidget {
  const KSectionHeader({
    super.key,
    required this.title,
    this.eyebrow,
    this.actionLabel,
    this.onAction,
  });

  final String title;
  final String? eyebrow;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.end,
    children: [
      Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (eyebrow != null) ...[
              Text(
                eyebrow!.toUpperCase(),
                semanticsLabel: eyebrow,
                style: context.textStyles.eyebrow,
              ),
              const SizedBox(height: KSpace.xs),
            ],
            Semantics(
              header: true,
              child: Text(title, style: context.text.headlineSmall),
            ),
          ],
        ),
      ),
      if (actionLabel != null)
        TextButton(onPressed: onAction, child: Text(actionLabel!)),
    ],
  );
}

/// Selectable pill used for interests, translations and filters.
class KChoicePill extends StatelessWidget {
  const KChoicePill({
    super.key,
    required this.label,
    required this.selected,
    required this.onSelected,
    this.icon,
  });

  final String label;
  final bool selected;
  final ValueChanged<bool>? onSelected;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final scheme = context.colors;
    return FilterChip(
      label: Text(label),
      labelStyle: context.text.labelMedium?.copyWith(
        color: selected ? scheme.onPrimary : scheme.onSurface,
      ),
      avatar: icon == null
          ? null
          : Icon(
              icon,
              size: 18,
              color: selected ? scheme.onPrimary : context.palette.goldInk,
            ),
      selected: selected,
      onSelected: onSelected,
      side: BorderSide(color: selected ? scheme.primary : scheme.outline),
    );
  }
}
