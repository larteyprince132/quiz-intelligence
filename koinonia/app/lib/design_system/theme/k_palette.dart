import 'package:material_ui/material_ui.dart';

import '../tokens/k_colors.dart';
import '../tokens/k_typography.dart';

/// Brand colours that Material's [ColorScheme] has no slot for.
/// Access with `context.palette`.
@immutable
class KPalette extends ThemeExtension<KPalette> {
  const KPalette({
    required this.gold,
    required this.goldInk,
    required this.goldMist,
    required this.inkMuted,
    required this.inkSubtle,
    required this.surfaceRaised,
    required this.success,
    required this.heroGradient,
    required this.heroInk,
    required this.shadow,
  });

  static const light = KPalette(
    gold: KColors.gold,
    goldInk: KColors.goldInk,
    goldMist: KColors.goldMist,
    inkMuted: KColors.inkMuted,
    inkSubtle: KColors.inkSubtle,
    surfaceRaised: KColors.paperWhite,
    success: KColors.successLight,
    heroGradient: [Color(0xFF1F3B33), Color(0xFF203247), Color(0xFF24324A)],
    heroInk: Color(0xFFF7F1E4),
    shadow: Color(0x1A3B2F1A),
  );

  static const dark = KPalette(
    gold: KColors.candle,
    goldInk: KColors.candleInk,
    goldMist: KColors.candleDeep,
    inkMuted: KColors.nightInkMuted,
    inkSubtle: KColors.nightInkSubtle,
    surfaceRaised: KColors.nightContainer,
    success: KColors.successDark,
    heroGradient: [Color(0xFF1A3A31), Color(0xFF17283A), Color(0xFF141E2E)],
    heroInk: Color(0xFFF1EADC),
    shadow: Color(0x66000000),
  );

  /// Decorative gold: rules, icons, ornaments. Not for small text.
  final Color gold;

  /// Gold that meets WCAG AA contrast for text on the background.
  final Color goldInk;

  /// Pale gold wash for highlights and badges.
  final Color goldMist;

  final Color inkMuted;
  final Color inkSubtle;

  /// Cards and sheets that sit above the page.
  final Color surfaceRaised;

  final Color success;

  /// Hero cards (verse of the day, welcome). Top-left → bottom-right.
  final List<Color> heroGradient;

  /// Text on [heroGradient].
  final Color heroInk;

  /// Soft, warm shadow colour.
  final Color shadow;

  @override
  KPalette copyWith({
    Color? gold,
    Color? goldInk,
    Color? goldMist,
    Color? inkMuted,
    Color? inkSubtle,
    Color? surfaceRaised,
    Color? success,
    List<Color>? heroGradient,
    Color? heroInk,
    Color? shadow,
  }) =>
      KPalette(
        gold: gold ?? this.gold,
        goldInk: goldInk ?? this.goldInk,
        goldMist: goldMist ?? this.goldMist,
        inkMuted: inkMuted ?? this.inkMuted,
        inkSubtle: inkSubtle ?? this.inkSubtle,
        surfaceRaised: surfaceRaised ?? this.surfaceRaised,
        success: success ?? this.success,
        heroGradient: heroGradient ?? this.heroGradient,
        heroInk: heroInk ?? this.heroInk,
        shadow: shadow ?? this.shadow,
      );

  @override
  KPalette lerp(KPalette? other, double t) {
    if (other == null) return this;
    Color l(Color a, Color b) => Color.lerp(a, b, t)!;
    return KPalette(
      gold: l(gold, other.gold),
      goldInk: l(goldInk, other.goldInk),
      goldMist: l(goldMist, other.goldMist),
      inkMuted: l(inkMuted, other.inkMuted),
      inkSubtle: l(inkSubtle, other.inkSubtle),
      surfaceRaised: l(surfaceRaised, other.surfaceRaised),
      success: l(success, other.success),
      heroGradient: [
        for (var i = 0; i < heroGradient.length; i++)
          l(heroGradient[i], other.heroGradient[i]),
      ],
      heroInk: l(heroInk, other.heroInk),
      shadow: l(shadow, other.shadow),
    );
  }
}

/// Short accessors for theme data used throughout the UI.
extension KThemeContext on BuildContext {
  ThemeData get theme => Theme.of(this);
  ColorScheme get colors => Theme.of(this).colorScheme;
  TextTheme get text => Theme.of(this).textTheme;
  KPalette get palette => Theme.of(this).extension<KPalette>()!;
  KTextStyles get textStyles => Theme.of(this).extension<KTextStyles>()!;
  bool get isDark => Theme.of(this).brightness == Brightness.dark;
}
