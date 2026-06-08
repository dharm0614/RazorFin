import { createNavigationContainerRef } from '@react-navigation/native';

import type { RootStackParamList } from './types';

export const navigationRef = createNavigationContainerRef<RootStackParamList>();

export function navigateToLogin(): void {
  if (navigationRef.isReady()) {
    navigationRef.reset({
      index: 0,
      routes: [{ name: 'Auth', params: { screen: 'Login' } }],
    });
  }
}

export function navigateToResetPassword(token: string): void {
  if (!navigationRef.isReady()) {
    return;
  }
  navigationRef.reset({
    index: 0,
    routes: [
      {
        name: 'Auth',
        state: {
          routes: [
            { name: 'Login' as const },
            { name: 'ResetPassword' as const, params: { token } },
          ],
          index: 1,
        },
      },
    ],
  });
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

export function navigateToEarningsCalendar(): void {
  if (!navigationRef.isReady()) return;
  navigationRef.navigate('EarningsCalendar');
}

export function navigateToHome(): void {
  if (!navigationRef.isReady()) return;
  navigationRef.navigate('Main', {
    screen: 'Home',
    params: { screen: 'Home' },
  });
}
