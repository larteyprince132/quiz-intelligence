import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/router/routes.dart';
import '../../../core/config/brand.dart';
import '../../../design_system/design_system.dart';

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  static const _gilt = Color(0xFFDDBF80);

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Scaffold(
        body: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: IntrinsicHeight(
                child: Column(
                  children: [
                    Expanded(child: _hero(context, palette)),
                    SafeArea(
                      top: false,
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(
                          KSpace.page,
                          KSpace.xxl,
                          KSpace.page,
                          KSpace.lg,
                        ),
                        child: KContentWidth(
                          child: Column(
                            children: [
                              KButton(
                                label: 'Create an account',
                                onPressed: () => context.push(Routes.register),
                              ),
                              const SizedBox(height: KSpace.md),
                              KButton.secondary(
                                label: 'I already have an account',
                                onPressed: () => context.push(Routes.signIn),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _hero(BuildContext context, KPalette palette) => Container(
    width: double.infinity,
    decoration: BoxDecoration(
      borderRadius: const BorderRadius.vertical(
        bottom: Radius.circular(KSpace.x4),
      ),
      gradient: LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: palette.heroGradient,
      ),
    ),
    child: DecoratedBox(
      decoration: BoxDecoration(
        gradient: RadialGradient(
          center: const Alignment(0.9, -1.1),
          radius: 1.2,
          colors: [_gilt.withValues(alpha: 0.34), _gilt.withValues(alpha: 0)],
        ),
      ),
      child: SafeArea(
        bottom: false,
        child: Padding(
          padding: const EdgeInsets.all(KSpace.x3),
          child: KContentWidth(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                KWordmark(size: 28, color: palette.heroInk),
                const Spacer(),
                const SizedBox(height: KSpace.x5),
                Text(
                  Brand.tagline,
                  style: context.text.displayMedium?.copyWith(
                    color: palette.heroInk,
                  ),
                ),
                const SizedBox(height: KSpace.xxl),
                const KGoldRule(width: 72, color: _gilt),
                const SizedBox(height: KSpace.lg),
                Text(
                  'And they continued stedfastly in the apostles’ doctrine '
                  'and fellowship, and in breaking of bread, and in prayers.',
                  style: context.textStyles.scripture.copyWith(
                    color: palette.heroInk.withValues(alpha: 0.86),
                    fontSize: 17,
                  ),
                ),
                const SizedBox(height: KSpace.md),
                Text(
                  'ACTS 2:42 · KJV',
                  semanticsLabel: 'Acts 2:42, King James Version',
                  style: context.textStyles.reference.copyWith(color: _gilt),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
