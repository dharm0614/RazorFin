import { createNavigationContainerRef } from '@react-navigation/native';

import type { RootStackParamList } from './types';

export const navigationRef = createNavigationContainerRef<RootStackParamList>();

export function navigateToLogin(): void {
  if (navigationRef.isReady()) {
    navigationRef.reset({
      index: 0,
      routes: [{ name: 'Auth' }],
    });
  }
}

export function navigateToAlertDetail(alertId: string, ticker?: string): void {
  if (!navigationRef.isReady()) return;
  navigationRef.navigate('Main', {
    screen: 'Home',
    params: {
      screen: 'AlertDetail',
      params: { alertId, ticker },
    },
  });
}

export function navigateToCompanyProfile(ticker: string): void {
  if (!navigationRef.isReady()) return;
  navigationRef.navigate('Main', {
    screen: 'Home',
    params: {
      screen: 'CompanyProfile',
      params: { ticker, fromScreen: 'home' as const },
    },
  });
}

export function navigateToEarningsBrief(ticker: string): void {
  if (!navigationRef.isReady()) return;
  navigationRef.navigate('EarningsBrief', { ticker });
}
