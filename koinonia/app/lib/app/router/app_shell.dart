import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../design_system/design_system.dart';
import 'routes.dart';

/// Bottom navigation around the five main tabs. Each tab keeps its own
/// scroll position and history.
class AppShell extends StatelessWidget {
  const AppShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

  static const _destinations = [
    KNavDestination(
      label: 'Home',
      icon: Icons.wb_twilight_outlined,
      selectedIcon: Icons.wb_twilight_rounded,
    ),
    KNavDestination(
      label: 'Bible',
      icon: Icons.menu_book_outlined,
      selectedIcon: Icons.menu_book_rounded,
    ),
    KNavDestination(
      label: 'Community',
      icon: Icons.diversity_3_outlined,
      selectedIcon: Icons.diversity_3_rounded,
    ),
    KNavDestination(
      label: 'Messages',
      icon: Icons.chat_bubble_outline_rounded,
      selectedIcon: Icons.chat_bubble_rounded,
    ),
    KNavDestination(
      label: 'Profile',
      icon: Icons.person_outline_rounded,
      selectedIcon: Icons.person_rounded,
    ),
  ];

  @override
  Widget build(BuildContext context) => Scaffold(
    body: shell,
    bottomNavigationBar: KNavigationBar(
      destinations: _destinations,
      currentIndex: shell.currentIndex,
      // Tapping the current tab returns to its first page.
      onSelected: (i) =>
          shell.goBranch(i, initialLocation: i == shell.currentIndex),
    ),
  );
}

class NotFoundScreen extends StatelessWidget {
  const NotFoundScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(),
    body: KEmptyState(
      icon: Icons.explore_off_outlined,
      title: 'Page not found',
      message: 'That link doesn’t lead anywhere in the app.',
      action: KButton(
        label: 'Go home',
        expand: false,
        onPressed: () => context.go(Routes.home),
      ),
    ),
  );
}
