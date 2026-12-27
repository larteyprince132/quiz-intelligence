import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';

class KNavDestination {
  const KNavDestination({
    required this.label,
    required this.icon,
    required this.selectedIcon,
  });

  final String label;
  final IconData icon;
  final IconData selectedIcon;
}

/// Bottom navigation: quiet hairline bar, with a small gold marker that
/// slides to the active tab like a ribbon bookmark.
class KNavigationBar extends StatelessWidget {
  const KNavigationBar({
    super.key,
    required this.destinations,
    required this.currentIndex,
    required this.onSelected,
  });

  final List<KNavDestination> destinations;
  final int currentIndex;
  final ValueChanged<int> onSelected;

  @override
  Widget build(BuildContext context) {
    final scheme = context.colors;
    final count = destinations.length;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: context.palette.surfaceRaised,
        border: Border(top: BorderSide(color: scheme.outlineVariant)),
      ),
      child: SafeArea(
        top: false,
        child: Align(
          heightFactor: 1,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: Stack(
              children: [
                AnimatedAlign(
                  duration: KMotion.medium,
                  curve: KMotion.standard,
                  alignment: Alignment(
                    count == 1 ? 0 : -1 + 2 * currentIndex / (count - 1),
                    -1,
                  ),
                  child: FractionallySizedBox(
                    widthFactor: 1 / count,
                    child: Center(
                      heightFactor: 1,
                      child: Container(
                        width: 22,
                        height: 3,
                        decoration: BoxDecoration(
                          color: context.palette.gold,
                          borderRadius: const BorderRadius.vertical(
                            bottom: Radius.circular(3),
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
                Row(
                  children: [
                    for (var i = 0; i < count; i++)
                      Expanded(child: _item(context, i)),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _item(BuildContext context, int i) {
    final d = destinations[i];
    final selected = i == currentIndex;
    final color = selected ? context.colors.primary : context.palette.inkMuted;
    return Semantics(
      container: true,
      button: true,
      selected: selected,
      label: '${d.label}, tab ${i + 1} of ${destinations.length}',
      excludeSemantics: true,
      onTap: () => onSelected(i),
      child: InkResponse(
        radius: 44,
        onTap: () {
          HapticFeedback.selectionClick();
          onSelected(i);
        },
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: KSpace.md),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(selected ? d.selectedIcon : d.icon, color: color, size: 24),
              const SizedBox(height: KSpace.xs),
              Text(
                d.label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                // Large text is capped here so five labels always fit.
                textScaler: MediaQuery.textScalerOf(
                  context,
                ).clamp(maxScaleFactor: 1.2),
                style: context.text.labelSmall?.copyWith(
                  color: color,
                  letterSpacing: 0.1,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
