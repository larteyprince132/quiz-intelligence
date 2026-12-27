import 'package:cached_network_image/cached_network_image.dart';
import 'package:material_ui/material_ui.dart';

import '../theme/k_palette.dart';
import '../tokens/k_typography.dart';
import 'k_loading.dart';

/// Circular profile photo with a typographic fallback: the person's initials
/// in serif on a tint derived from their name, so members without photos
/// remain distinguishable.
class KAvatar extends StatelessWidget {
  const KAvatar({
    super.key,
    required this.name,
    this.imageUrl,
    this.size = 44,
    this.ring = false,
  });

  final String name;
  final String? imageUrl;
  final double size;

  /// Thin gold ring; used for the member's own profile header.
  final bool ring;

  static String initialsOf(String name) {
    final parts =
        name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
    if (parts.isEmpty) return '·';
    final first = parts.first.characters.first;
    if (parts.length == 1) return first.toUpperCase();
    return (first + parts.last.characters.first).toUpperCase();
  }

  @override
  Widget build(BuildContext context) {
    final fallback = _Initials(name: name, size: size);
    final url = imageUrl;

    Widget avatar = ClipOval(
      child: SizedBox.square(
        dimension: size,
        child: (url == null || url.isEmpty)
            ? fallback
            : CachedNetworkImage(
                imageUrl: url,
                fit: BoxFit.cover,
                memCacheWidth:
                    (size * MediaQuery.devicePixelRatioOf(context)).round(),
                placeholder: (_, _) => KSkeleton.circle(size: size),
                errorWidget: (_, _, _) => fallback,
              ),
      ),
    );

    if (ring) {
      avatar = Container(
        padding: const EdgeInsets.all(4),
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          border: Border.all(color: context.palette.gold, width: 1.5),
        ),
        child: avatar,
      );
    }

    return Semantics(
      image: true,
      label: 'Profile photo of $name',
      excludeSemantics: true,
      child: avatar,
    );
  }
}

class _Initials extends StatelessWidget {
  const _Initials({required this.name, required this.size});

  final String name;
  final double size;

  @override
  Widget build(BuildContext context) {
    final scheme = context.colors;
    // Deterministic but calm: pick one of three brand tints by name.
    final tints = [
      (scheme.primaryContainer, scheme.onPrimaryContainer),
      (scheme.secondaryContainer, scheme.onSecondaryContainer),
      (scheme.tertiaryContainer, scheme.onTertiaryContainer),
    ];
    final hash = name.codeUnits.fold<int>(0, (a, b) => (a * 31 + b) & 0x7fffffff);
    final (bg, fg) = tints[hash % tints.length];
    return ColoredBox(
      color: bg,
      child: Center(
        child: Text(
          KAvatar.initialsOf(name),
          textScaler: TextScaler.noScaling,
          style: TextStyle(
            fontFamily: KFonts.serif,
            fontSize: size * 0.4,
            height: 1,
            fontWeight: FontWeight.w500,
            color: fg,
          ),
        ),
      ),
    );
  }
}
