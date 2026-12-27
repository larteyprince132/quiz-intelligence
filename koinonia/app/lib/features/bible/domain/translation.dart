/// A Bible translation we are legally able to distribute.
///
/// Phase 1 only stores the reader's preference. The text itself, and the
/// downloadable translation registry, arrive with the Bible engine (Phase 2).
/// Never add a translation here without recording its licence in
/// docs/API_AND_SERVICES.md.
enum Translation {
  bsb('BSB', 'Berean Standard Bible', 'Clear modern English'),
  web('WEB', 'World English Bible', 'Modern, close to the originals'),
  kjv('KJV', 'King James Version', 'Classic English, 1769'),
  asv('ASV', 'American Standard Version', 'Formal and literal, 1901');

  const Translation(this.abbreviation, this.fullName, this.description);

  final String abbreviation;
  final String fullName;
  final String description;

  static Translation? tryParse(Object? id) {
    for (final t in values) {
      if (t.name == id) return t;
    }
    return null;
  }
}
