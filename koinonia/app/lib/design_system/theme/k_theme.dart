import 'package:cupertino_ui/cupertino_ui.dart'
    show CupertinoPageTransitionsBuilder;
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../tokens/k_colors.dart';
import '../tokens/k_spacing.dart';
import '../tokens/k_typography.dart';
import 'k_palette.dart';

/// Builds the light and dark [ThemeData]. Every Material component is
/// themed here so feature code rarely needs to style widgets by hand.
abstract final class KTheme {
  static ThemeData light() => _build(
        brightness: Brightness.light,
        scheme: const ColorScheme(
          brightness: Brightness.light,
          primary: KColors.evergreen,
          onPrimary: KColors.ivory,
          primaryContainer: KColors.evergreenMist,
          onPrimaryContainer: KColors.evergreenDeep,
          secondary: KColors.navy,
          onSecondary: KColors.ivory,
          secondaryContainer: KColors.navyMist,
          onSecondaryContainer: KColors.navy,
          tertiary: KColors.goldInk,
          onTertiary: KColors.paperWhite,
          tertiaryContainer: KColors.goldMist,
          onTertiaryContainer: Color(0xFF4A3712),
          error: KColors.errorLight,
          onError: KColors.paperWhite,
          errorContainer: KColors.errorMistLight,
          onErrorContainer: Color(0xFF5A1A12),
          surface: KColors.ivory,
          onSurface: KColors.ink,
          onSurfaceVariant: KColors.inkMuted,
          surfaceContainerLowest: KColors.paperWhite,
          surfaceContainerLow: KColors.parchment,
          surfaceContainer: Color(0xFFF3EDE1),
          surfaceContainerHigh: KColors.sand,
          surfaceContainerHighest: KColors.sandDeep,
          outline: KColors.rule,
          outlineVariant: KColors.ruleSoft,
          inverseSurface: Color(0xFF26302C),
          onInverseSurface: KColors.ivory,
          inversePrimary: KColors.sage,
          shadow: Color(0xFF3B2F1A),
          scrim: Color(0xFF0E1412),
        ),
        palette: KPalette.light,
      );

  static ThemeData dark() => _build(
        brightness: Brightness.dark,
        scheme: const ColorScheme(
          brightness: Brightness.dark,
          primary: KColors.sage,
          onPrimary: Color(0xFF0D2A21),
          primaryContainer: KColors.sageDeep,
          onPrimaryContainer: KColors.sageMist,
          secondary: KColors.dusk,
          onSecondary: Color(0xFF14213A),
          secondaryContainer: KColors.duskDeep,
          onSecondaryContainer: Color(0xFFDCE4F2),
          tertiary: KColors.candleInk,
          onTertiary: Color(0xFF2E2310),
          tertiaryContainer: KColors.candleDeep,
          onTertiaryContainer: Color(0xFFF1E2C2),
          error: KColors.errorDark,
          onError: Color(0xFF3D0E08),
          errorContainer: KColors.errorDeepDark,
          onErrorContainer: Color(0xFFFFDAD3),
          surface: KColors.nightBackground,
          onSurface: KColors.nightInk,
          onSurfaceVariant: KColors.nightInkMuted,
          surfaceContainerLowest: Color(0xFF0B100E),
          surfaceContainerLow: KColors.nightContainerLow,
          surfaceContainer: KColors.nightContainer,
          surfaceContainerHigh: KColors.nightContainerHigh,
          surfaceContainerHighest: KColors.nightContainerHighest,
          outline: KColors.nightRule,
          outlineVariant: KColors.nightRuleSoft,
          inverseSurface: KColors.nightInk,
          onInverseSurface: KColors.nightBackground,
          inversePrimary: KColors.evergreen,
          shadow: Color(0xFF000000),
          scrim: Color(0xFF000000),
        ),
        palette: KPalette.dark,
      );

  static ThemeData _build({
    required Brightness brightness,
    required ColorScheme scheme,
    required KPalette palette,
  }) {
    final text = KTypography.textTheme(scheme.onSurface, palette.inkMuted);
    final isDark = brightness == Brightness.dark;

    final inputBorder = OutlineInputBorder(
      borderRadius: KRadius.mdAll,
      borderSide: BorderSide(color: scheme.outline),
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      scaffoldBackgroundColor: scheme.surface,
      canvasColor: scheme.surface,
      fontFamily: KFonts.sans,
      textTheme: text,
      splashFactory: InkSparkle.splashFactory,
      visualDensity: VisualDensity.standard,
      materialTapTargetSize: MaterialTapTargetSize.padded,
      extensions: [
        palette,
        KTextStyles.from(ink: scheme.onSurface, accent: palette.goldInk),
      ],
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: FadeForwardsPageTransitionsBuilder(),
          TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.macOS: CupertinoPageTransitionsBuilder(),
        },
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: scheme.surface,
        surfaceTintColor: Colors.transparent,
        foregroundColor: scheme.onSurface,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleSpacing: KSpace.page,
        titleTextStyle: text.headlineSmall,
        systemOverlayStyle:
            isDark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(64, 54),
          padding: const EdgeInsets.symmetric(horizontal: KSpace.xxl),
          shape: const RoundedRectangleBorder(borderRadius: KRadius.lgAll),
          textStyle: text.labelLarge,
          backgroundColor: scheme.primary,
          foregroundColor: scheme.onPrimary,
          disabledBackgroundColor: scheme.onSurface.withValues(alpha: 0.10),
          disabledForegroundColor: scheme.onSurface.withValues(alpha: 0.38),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(64, 54),
          padding: const EdgeInsets.symmetric(horizontal: KSpace.xxl),
          shape: const RoundedRectangleBorder(borderRadius: KRadius.lgAll),
          side: BorderSide(color: scheme.outline),
          foregroundColor: scheme.onSurface,
          textStyle: text.labelLarge,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: const Size(48, 44),
          padding: const EdgeInsets.symmetric(horizontal: KSpace.md),
          shape: const RoundedRectangleBorder(borderRadius: KRadius.mdAll),
          foregroundColor: scheme.primary,
          textStyle: text.labelLarge,
        ),
      ),
      iconButtonTheme: IconButtonThemeData(
        style: IconButton.styleFrom(foregroundColor: scheme.onSurface),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: isDark ? scheme.surfaceContainerLow : KColors.paperWhite,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: KSpace.lg,
          vertical: KSpace.lg,
        ),
        border: inputBorder,
        enabledBorder: inputBorder,
        focusedBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: scheme.primary, width: 1.6),
        ),
        errorBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: scheme.error),
        ),
        focusedErrorBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: scheme.error, width: 1.6),
        ),
        disabledBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: scheme.outlineVariant),
        ),
        hintStyle: text.bodyLarge?.copyWith(color: palette.inkSubtle),
        labelStyle: text.bodyLarge?.copyWith(color: palette.inkMuted),
        floatingLabelStyle: text.labelMedium?.copyWith(color: scheme.primary),
        helperStyle: text.bodySmall,
        errorStyle: text.bodySmall?.copyWith(color: scheme.error),
        prefixIconColor: palette.inkSubtle,
        suffixIconColor: palette.inkSubtle,
      ),
      cardTheme: CardThemeData(
        color: palette.surfaceRaised,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: KRadius.xlAll,
          side: BorderSide(color: scheme.outlineVariant),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: isDark ? scheme.surfaceContainer : KColors.paperWhite,
        selectedColor: scheme.primary,
        disabledColor: scheme.surfaceContainerHigh,
        labelStyle: text.labelMedium,
        secondaryLabelStyle: text.labelMedium?.copyWith(color: scheme.onPrimary),
        side: BorderSide(color: scheme.outline),
        shape: const StadiumBorder(),
        padding: const EdgeInsets.symmetric(
          horizontal: KSpace.md,
          vertical: KSpace.sm,
        ),
        showCheckmark: false,
      ),
      dividerTheme: DividerThemeData(
        color: scheme.outlineVariant,
        thickness: 1,
        space: 1,
      ),
      listTileTheme: ListTileThemeData(
        contentPadding: const EdgeInsets.symmetric(horizontal: KSpace.page),
        minVerticalPadding: KSpace.md,
        iconColor: palette.inkMuted,
        titleTextStyle: text.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
        subtitleTextStyle: text.bodySmall,
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected)
              ? scheme.onPrimary
              : palette.inkSubtle,
        ),
        trackColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected)
              ? scheme.primary
              : scheme.surfaceContainerHigh,
        ),
        trackOutlineColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected)
              ? Colors.transparent
              : scheme.outline,
        ),
      ),
      radioTheme: RadioThemeData(
        fillColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected)
              ? scheme.primary
              : palette.inkSubtle,
        ),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(
        color: scheme.primary,
        linearTrackColor: scheme.surfaceContainerHigh,
        circularTrackColor: Colors.transparent,
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: palette.surfaceRaised,
        surfaceTintColor: Colors.transparent,
        modalBackgroundColor: palette.surfaceRaised,
        showDragHandle: true,
        dragHandleColor: scheme.outline,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(KRadius.xxl)),
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: palette.surfaceRaised,
        surfaceTintColor: Colors.transparent,
        shape: const RoundedRectangleBorder(borderRadius: KRadius.xxlAll),
        titleTextStyle: text.headlineSmall,
        contentTextStyle: text.bodyMedium?.copyWith(color: palette.inkMuted),
      ),
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: scheme.inverseSurface,
        contentTextStyle:
            text.bodyMedium?.copyWith(color: scheme.onInverseSurface),
        actionTextColor: isDark ? KColors.goldInk : KColors.candle,
        shape: const RoundedRectangleBorder(borderRadius: KRadius.lgAll),
        insetPadding: const EdgeInsets.fromLTRB(
          KSpace.lg,
          0,
          KSpace.lg,
          KSpace.lg,
        ),
      ),
      tooltipTheme: TooltipThemeData(
        decoration: BoxDecoration(
          color: scheme.inverseSurface,
          borderRadius: KRadius.smAll,
        ),
        textStyle: text.labelMedium?.copyWith(color: scheme.onInverseSurface),
      ),
      textSelectionTheme: TextSelectionThemeData(
        cursorColor: scheme.primary,
        selectionColor: palette.gold.withValues(alpha: 0.32),
        selectionHandleColor: scheme.primary,
      ),
    );
  }
}
