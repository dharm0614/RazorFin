import type { NavigationState, PartialState } from '@react-navigation/native';
import type { BottomTabNavigationProp } from '@react-navigation/bottom-tabs';

import type { MainTabParamList } from './types';

type TabState = NavigationState | PartialState<NavigationState> | undefined;

/** How deep the Home stack is (0 = portfolio home screen). */
export function homeStackIndex(tabState: TabState): number {
  const homeRoute = tabState?.routes?.find((r) => r.name === 'Home');
  const stack = homeRoute?.state;
  if (stack && typeof stack.index === 'number') {
    return stack.index;
  }
  return 0;
}

/**
 * Home tab behavior:
 * - From another tab → switch to Home and keep stack (e.g. return to open chat).
 * - Already on Home tab with nested screens → pop to Home root.
 * - Already on Home root → no-op.
 */
export function navigateHomeTab(
  navigation: BottomTabNavigationProp<MainTabParamList>,
  tabState: TabState,
  isHomeTabFocused: boolean
): void {
  if (!isHomeTabFocused) {
    navigation.navigate('Home');
    return;
  }
  if (homeStackIndex(tabState) > 0) {
    navigation.navigate('Home', { screen: 'Home' });
  }
}
