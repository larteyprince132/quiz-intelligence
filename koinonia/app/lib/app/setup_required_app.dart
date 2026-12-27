import 'package:material_ui/material_ui.dart';

import '../design_system/design_system.dart';

/// Developer-facing screen for a build with no Firebase configuration.
class SetupRequiredApp extends StatelessWidget {
  const SetupRequiredApp({super.key, required this.environment});

  final String environment;

  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    theme: KTheme.light(),
    darkTheme: KTheme.dark(),
    home: Scaffold(
      body: SafeArea(
        child: KEmptyState(
          icon: Icons.settings_suggest_outlined,
          title: 'Firebase isn’t connected',
          message:
              'This build targets “$environment”, which has no Firebase '
              'configuration yet. Follow “Connect a real Firebase project” '
              'in koinonia/README.md, or run with APP_ENV=emulator.',
        ),
      ),
    ),
  );
}
