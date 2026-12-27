/// The backend environment the app talks to.
///
/// Chosen at build time with `--dart-define=APP_ENV=<name>`:
///
/// | Value      | Backend                                                  |
/// |------------|----------------------------------------------------------|
/// | `emulator` | Firebase Local Emulator Suite, project `demo-koinonia`.  |
/// | `dev`      | Real Firebase project for day-to-day development.        |
/// | `staging`  | Real Firebase project mirroring production.              |
/// | `prod`     | Production Firebase project.                             |
///
/// `emulator` is the default so a fresh checkout can run without any
/// Firebase credentials. It never touches a real project.
enum AppEnvironment {
  emulator,
  dev,
  staging,
  prod;

  static const String _raw = String.fromEnvironment(
    'APP_ENV',
    defaultValue: 'emulator',
  );

  /// The environment selected for this build.
  static final AppEnvironment current = parse(_raw);

  /// Parses an `APP_ENV` value, rejecting anything unknown so a typo in a
  /// build command fails loudly instead of silently hitting production.
  static AppEnvironment parse(String value) {
    for (final env in values) {
      if (env.name == value) return env;
    }
    throw ArgumentError.value(
      value,
      'APP_ENV',
      'Expected one of ${values.map((e) => e.name).join(', ')}',
    );
  }

  bool get usesEmulators => this == AppEnvironment.emulator;
  bool get isProduction => this == AppEnvironment.prod;

  /// Host that the emulators listen on. Android emulators reach the host
  /// machine through 10.0.2.2; override with `--dart-define=EMULATOR_HOST=`.
  static const String emulatorHost = String.fromEnvironment(
    'EMULATOR_HOST',
    defaultValue: 'localhost',
  );
}
