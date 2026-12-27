import 'package:material_ui/material_ui.dart';

/// Raw colour palette. Widgets should not use these directly — read them
/// through `Theme.of(context).colorScheme` or `context.palette` so light and
/// dark themes stay correct.
///
/// Palette story: warm ivory paper, deep evergreen ink, a navy counterpoint
/// and a little muted gold — used sparingly, like gilt on a page edge.
abstract final class KColors {
  // ── Light ────────────────────────────────────────────────────────────────
  static const ivory = Color(0xFFF6F1E7); // app background
  static const parchment = Color(0xFFFBF8F2); // default surface
  static const paperWhite = Color(0xFFFFFDF9); // raised surface (cards)
  static const sand = Color(0xFFEFE7D8); // containers, input fill
  static const sandDeep = Color(0xFFE6DCC8); // pressed / highest container
  static const ink = Color(0xFF1A1D1B); // primary text
  static const inkMuted = Color(0xFF5E5A51); // secondary text
  static const inkSubtle = Color(0xFF8A8478); // hints, captions
  static const rule = Color(0xFFDCD2BF); // outlines
  static const ruleSoft = Color(0xFFE8E0D0); // dividers

  static const evergreen = Color(0xFF1F3B33); // primary
  static const evergreenDeep = Color(0xFF142A24);
  static const evergreenMist = Color(0xFFDCE7DF); // primary container
  static const navy = Color(0xFF24324A); // secondary
  static const navyMist = Color(0xFFDDE3EE);
  static const gold = Color(0xFFB48A44); // decorative only
  static const goldInk = Color(0xFF85642A); // gold that passes AA on ivory
  static const goldMist = Color(0xFFF1E6CF);

  static const errorLight = Color(0xFFA2382B);
  static const errorMistLight = Color(0xFFF6DEDA);
  static const successLight = Color(0xFF2F6B4F);

  // ── Dark ─────────────────────────────────────────────────────────────────
  // Not an inversion: surfaces lean green-black, text is warm ivory, and
  // the primary becomes a soft sage so it glows without shouting.
  static const nightBackground = Color(0xFF0E1412);
  static const nightSurface = Color(0xFF141C19);
  static const nightContainerLow = Color(0xFF18211E);
  static const nightContainer = Color(0xFF1C2622);
  static const nightContainerHigh = Color(0xFF222D29);
  static const nightContainerHighest = Color(0xFF29352F);
  static const nightInk = Color(0xFFECE6D9);
  static const nightInkMuted = Color(0xFFB3AC9F);
  static const nightInkSubtle = Color(0xFF857F74);
  static const nightRule = Color(0xFF3A4641);
  static const nightRuleSoft = Color(0xFF2A3430);

  static const sage = Color(0xFF9FC4B2); // dark primary
  static const sageDeep = Color(0xFF22443A); // dark primary container
  static const sageMist = Color(0xFFCFE5D9);
  static const dusk = Color(0xFFAFC0DC); // dark secondary
  static const duskDeep = Color(0xFF2B3A55);
  static const candle = Color(0xFFD2B06E); // dark gold
  static const candleInk = Color(0xFFDDBF80);
  static const candleDeep = Color(0xFF3B3221);

  static const errorDark = Color(0xFFF2A497);
  static const errorDeepDark = Color(0xFF5C1F17);
  static const successDark = Color(0xFF8FD0AE);
}
