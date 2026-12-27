import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_spacing.dart';

/// Three softly breathing dots. Calmer than a spinner; used inside buttons
/// and for page-level loading.
class KLoadingDots extends StatefulWidget {
  const KLoadingDots({super.key, this.color, this.size = 8});

  final Color? color;
  final double size;

  @override
  State<KLoadingDots> createState() => _KLoadingDotsState();
}

class _KLoadingDotsState extends State<KLoadingDots>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
  )..repeat();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = widget.color ?? context.colors.primary;
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Semantics(
      label: 'Loading',
      child: SizedBox(
        height: widget.size * 2,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) => Row(
            mainAxisSize: MainAxisSize.min,
            children: List.generate(3, (i) {
              // Each dot peaks a third of a cycle after the previous one.
              final phase = (_controller.value - i / 3) * 2 * math.pi;
              final t = reduceMotion ? 1.0 : (math.sin(phase) + 1) / 2;
              return Padding(
                padding: EdgeInsets.symmetric(horizontal: widget.size * 0.35),
                child: Opacity(
                  opacity: 0.35 + 0.65 * t,
                  child: Transform.scale(
                    scale: 0.75 + 0.25 * t,
                    child: Container(
                      width: widget.size,
                      height: widget.size,
                      decoration: BoxDecoration(
                        color: color,
                        shape: BoxShape.circle,
                      ),
                    ),
                  ),
                ),
              );
            }),
          ),
        ),
      ),
    );
  }
}

/// Centered page-level loading state.
class KPageLoader extends StatelessWidget {
  const KPageLoader({super.key, this.message});

  final String? message;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const KLoadingDots(size: 9),
          if (message != null) ...[
            const SizedBox(height: KSpace.lg),
            Text(message!, style: context.text.bodySmall),
          ],
        ],
      ),
    );
  }
}

/// A shimmering placeholder block for skeleton layouts.
class KSkeleton extends StatefulWidget {
  const KSkeleton({
    super.key,
    this.width,
    this.height = 14,
    this.borderRadius = KRadius.smAll,
    this.shape = BoxShape.rectangle,
  });

  const KSkeleton.circle({super.key, required double size})
      : width = size,
        height = size,
        borderRadius = null,
        shape = BoxShape.circle;

  final double? width;
  final double height;
  final BorderRadius? borderRadius;
  final BoxShape shape;

  @override
  State<KSkeleton> createState() => _KSkeletonState();
}

class _KSkeletonState extends State<KSkeleton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1400),
  )..repeat();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final base = context.colors.surfaceContainerHigh;
    final highlight = context.colors.surfaceContainerLowest;
    return ExcludeSemantics(
      child: AnimatedBuilder(
        animation: _controller,
        builder: (context, _) {
          final dx = _controller.value * 3 - 1.5;
          return Container(
            width: widget.width,
            height: widget.height,
            decoration: BoxDecoration(
              shape: widget.shape,
              borderRadius: widget.borderRadius,
              gradient: LinearGradient(
                begin: Alignment(dx - 1, 0),
                end: Alignment(dx + 1, 0),
                colors: [base, highlight, base],
                stops: const [0.25, 0.5, 0.75],
              ),
            ),
          );
        },
      ),
    );
  }
}
