import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';

/// Raised paper surface with a hairline border. Tappable when [onTap] is set.
class KCard extends StatelessWidget {
  const KCard({
    super.key,
    required this.child,
    this.onTap,
    this.padding = const EdgeInsets.all(KSpace.xl),
    this.color,
    this.elevated = false,
    this.semanticLabel,
  });

  final Widget child;
  final VoidCallback? onTap;
  final EdgeInsetsGeometry padding;
  final Color? color;

  /// Adds a soft warm shadow. Reserve for one hero card per screen.
  final bool elevated;
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;
    final content = Padding(padding: padding, child: child);
    return Semantics(
      container: true,
      button: onTap != null,
      label: semanticLabel,
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: KRadius.xlAll,
          boxShadow: elevated
              ? [
                  BoxShadow(
                    color: palette.shadow,
                    blurRadius: 24,
                    offset: const Offset(0, 10),
                  ),
                ]
              : null,
        ),
        child: Material(
          color: color ?? palette.surfaceRaised,
          clipBehavior: Clip.antiAlias,
          shape: RoundedRectangleBorder(
            borderRadius: KRadius.xlAll,
            side: BorderSide(color: context.colors.outlineVariant),
          ),
          child: onTap == null
              ? content
              : InkWell(onTap: onTap, child: content),
        ),
      ),
    );
  }
}
