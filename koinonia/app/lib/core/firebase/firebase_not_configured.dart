/// Thrown when the build targets an environment whose Firebase configuration
/// has not been generated yet. Bootstrap catches it and shows setup steps
/// instead of crashing.
class FirebaseNotConfiguredException implements Exception {
  const FirebaseNotConfiguredException(this.environment);

  final String environment;

  @override
  String toString() =>
      'Firebase is not configured for "$environment". Run flutterfire '
      'configure as described in koinonia/README.md.';
}
