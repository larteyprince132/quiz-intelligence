import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';
import 'k_layout.dart';

/// Hero card for a featured passage: evergreen-to-navy gradient with a faint
/// "first light" glow in the corner.
class KScriptureCard extends StatelessWidget {
  const KScriptureCard({
    super.key,
    required this.eyebrow,
    required this.text,
    required this.reference,
    required this.translation,
    this.actions = const [],
  });

  final String eyebrow;
  final String text;
  final String reference;
  final String translation;
  final List<Widget> actions;

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;
    const gilt = Color(0xFFDDBF80); // reads on the gradient in both themes
    return Container(
      width: double.infinity,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        borderRadius: KRadius.xxlAll,
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: palette.heroGradient,
        ),
        boxShadow: [
          BoxShadow(
            color: palette.shadow,
            blurRadius: 28,
            offset: const Offset(0, 12),
          ),
        ],
      ),
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: RadialGradient(
            center: const Alignment(1.1, -1.2),
            radius: 1.3,
            colors: [gilt.withValues(alpha: 0.28), gilt.withValues(alpha: 0)],
          ),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(
            KSpace.xxl,
            KSpace.xxl,
            KSpace.xxl,
            KSpace.lg,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                eyebrow.toUpperCase(),
                semanticsLabel: eyebrow,
                style: context.textStyles.eyebrow.copyWith(color: gilt),
              ),
              const SizedBox(height: KSpace.lg),
              Text(
                text,
                style: context.textStyles.scriptureLarge.copyWith(
                  color: palette.heroInk,
                ),
              ),
              const SizedBox(height: KSpace.xl),
              const KGoldRule(width: 72, color: gilt),
              const SizedBox(height: KSpace.sm),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      '$reference · $translation'.toUpperCase(),
                      semanticsLabel: '$reference, $translation',
                      style: context.textStyles.reference.copyWith(color: gilt),
                    ),
                  ),
                  IconTheme.merge(
                    data: IconThemeData(color: palette.heroInk, size: 20),
                    child: Row(mainAxisSize: MainAxisSize.min, children: actions),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
