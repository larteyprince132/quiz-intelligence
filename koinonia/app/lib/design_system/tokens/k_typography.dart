import 'package:material_ui/material_ui.dart';

/// Type families and scale.
///
/// * **Newsreader** (serif) — display, headlines and Scripture. Its optical
///   design reads like a well-set book.
/// * **Manrope** (sans) — interface: titles, body, labels, navigation.
///
/// Both are bundled (SIL Open Font License) so text never shifts while a
/// font downloads, and the app works offline.
abstract final class KFonts {
  static const serif = 'Newsreader';
  static const sans = 'Manrope';
}

abstract final class KTypography {
  /// Material text theme, coloured later by the theme builder.
  static TextTheme textTheme(Color ink, Color inkMuted) {
    TextStyle serif(double size, double height,
            {FontWeight weight = FontWeight.w500, double spacing = 0}) =>
        TextStyle(
          fontFamily: KFonts.serif,
          fontSize: size,
          height: height,
          fontWeight: weight,
          letterSpacing: spacing,
          color: ink,
        );
    TextStyle sans(double size, double height,
            {FontWeight weight = FontWeight.w500,
            double spacing = 0,
            Color? color}) =>
        TextStyle(
          fontFamily: KFonts.sans,
          fontSize: size,
          height: height,
          fontWeight: weight,
          letterSpacing: spacing,
          color: color ?? ink,
        );

    return TextTheme(
      displayLarge: serif(44, 1.08, spacing: -0.8),
      displayMedium: serif(36, 1.1, spacing: -0.6),
      displaySmall: serif(30, 1.15, spacing: -0.4),
      headlineLarge: serif(28, 1.2, spacing: -0.3),
      headlineMedium: serif(24, 1.25, spacing: -0.2),
      headlineSmall: serif(21, 1.3, spacing: -0.1),
      titleLarge: sans(19, 1.3, weight: FontWeight.w700, spacing: -0.2),
      titleMedium: sans(16, 1.35, weight: FontWeight.w700, spacing: -0.1),
      titleSmall: sans(14, 1.4, weight: FontWeight.w700),
      bodyLarge: sans(16, 1.55),
      bodyMedium: sans(14.5, 1.5),
      bodySmall: sans(12.5, 1.45, color: inkMuted),
      labelLarge: sans(15, 1.2, weight: FontWeight.w700, spacing: 0.1),
      labelMedium: sans(13, 1.25, weight: FontWeight.w600),
      labelSmall: sans(11.5, 1.2, weight: FontWeight.w700, spacing: 0.6),
    );
  }
}

/// Text styles outside the Material scale. Access with `context.textStyles`.
@immutable
class KTextStyles extends ThemeExtension<KTextStyles> {
  const KTextStyles({
    required this.scripture,
    required this.scriptureLarge,
    required this.reference,
    required this.eyebrow,
    required this.brandWordmark,
  });

  factory KTextStyles.from({required Color ink, required Color accent}) {
    return KTextStyles(
      scripture: TextStyle(
        fontFamily: KFonts.serif,
        fontSize: 19,
        height: 1.6,
        fontWeight: FontWeight.w400,
        color: ink,
      ),
      scriptureLarge: TextStyle(
        fontFamily: KFonts.serif,
        fontSize: 24,
        height: 1.45,
        fontWeight: FontWeight.w400,
        letterSpacing: -0.2,
        color: ink,
      ),
      reference: TextStyle(
        fontFamily: KFonts.sans,
        fontSize: 12,
        height: 1.2,
        fontWeight: FontWeight.w700,
        letterSpacing: 1.4,
        color: accent,
      ),
      eyebrow: TextStyle(
        fontFamily: KFonts.sans,
        fontSize: 11.5,
        height: 1.2,
        fontWeight: FontWeight.w800,
        letterSpacing: 1.6,
        color: accent,
      ),
      brandWordmark: TextStyle(
        fontFamily: KFonts.serif,
        fontSize: 34,
        height: 1,
        fontWeight: FontWeight.w500,
        fontStyle: FontStyle.italic,
        letterSpacing: -0.5,
        color: ink,
      ),
    );
  }

  /// Verse text in readers and cards.
  final TextStyle scripture;

  /// Featured verse (verse of the day, hero cards).
  final TextStyle scriptureLarge;

  /// "JOHN 3:16 · KJV" style references. Render uppercase.
  final TextStyle reference;

  /// Small uppercase section labels.
  final TextStyle eyebrow;

  /// The product name as a typographic mark.
  final TextStyle brandWordmark;

  @override
  KTextStyles copyWith({
    TextStyle? scripture,
    TextStyle? scriptureLarge,
    TextStyle? reference,
    TextStyle? eyebrow,
    TextStyle? brandWordmark,
  }) =>
      KTextStyles(
        scripture: scripture ?? this.scripture,
        scriptureLarge: scriptureLarge ?? this.scriptureLarge,
        reference: reference ?? this.reference,
        eyebrow: eyebrow ?? this.eyebrow,
        brandWordmark: brandWordmark ?? this.brandWordmark,
      );

  @override
  KTextStyles lerp(KTextStyles? other, double t) {
    if (other == null) return this;
    return KTextStyles(
      scripture: TextStyle.lerp(scripture, other.scripture, t)!,
      scriptureLarge: TextStyle.lerp(scriptureLarge, other.scriptureLarge, t)!,
      reference: TextStyle.lerp(reference, other.reference, t)!,
      eyebrow: TextStyle.lerp(eyebrow, other.eyebrow, t)!,
      brandWordmark: TextStyle.lerp(brandWordmark, other.brandWordmark, t)!,
    );
  }
}
