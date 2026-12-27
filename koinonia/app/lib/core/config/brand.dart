/// Product naming in one place, so the working name can change without a
/// search-and-replace across the codebase.
abstract final class Brand {
  /// Working product name. "Koinonia" is the New Testament Greek word for
  /// fellowship and shared life (Acts 2:42).
  static const String name = 'Koinonia';

  static const String tagline = 'Scripture, church and fellowship — together.';

  static const String supportEmail = String.fromEnvironment(
    'SUPPORT_EMAIL',
    defaultValue: '',
  );
}
