import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../core/config/brand.dart';
import '../design_system/design_system.dart';
import '../features/settings/application/theme_mode_controller.dart';
import 'router/app_router.dart';

class KoinoniaApp extends ConsumerWidget {
  const KoinoniaApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => MaterialApp.router(
    title: Brand.name,
    debugShowCheckedModeBanner: false,
    theme: _light,
    darkTheme: _dark,
    themeMode: ref.watch(themeModeProvider),
    routerConfig: ref.watch(routerProvider),
    builder: (context, child) => AnnotatedRegion<SystemUiOverlayStyle>(
      value:
          (context.isDark
                  ? SystemUiOverlayStyle.light
                  : SystemUiOverlayStyle.dark)
              .copyWith(
                statusBarColor: Colors.transparent,
                systemNavigationBarColor: context.palette.surfaceRaised,
              ),
      child: child!,
    ),
  );

  static final _light = KTheme.light();
  static final _dark = KTheme.dark();
}
