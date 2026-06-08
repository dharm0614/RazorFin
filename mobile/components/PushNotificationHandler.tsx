import { useEffect } from 'react';
import * as Notifications from 'expo-notifications';

import { useAuth } from '../context/AuthContext';
import {
  navigateToAlertDetail,
  navigateToCompanyProfile,
  navigateToEarningsBrief,
  navigateToHome,
} from '../navigation/navigationRef';
import { syncPushTokensWithBackend } from '../services/notifications';

function handleNotificationData(data: Record<string, unknown>) {
  const type = typeof data.type === 'string' ? data.type : null;
  const alertId = typeof data.alert_id === 'string' ? data.alert_id : null;
  const ticker = typeof data.ticker === 'string' ? data.ticker : null;

  switch (type) {
    case 'filing_alert':
      if (alertId) {
        navigateToAlertDetail(alertId, ticker ?? undefined);
        return;
      }
      if (ticker) {
        navigateToCompanyProfile(ticker);
      }
      return;
    case 'earnings_brief':
    case 'earnings_date_reminder':
      if (ticker) {
        navigateToEarningsBrief(ticker);
      }
      return;
    case 'earnings_aftermath':
      if (ticker) {
        navigateToCompanyProfile(ticker);
      }
      return;
    case 'insider_alert':
      if (alertId) {
        navigateToAlertDetail(alertId, ticker ?? undefined);
        return;
      }
      if (ticker) {
        navigateToCompanyProfile(ticker);
      }
      return;
    case 'weekly_portfolio_digest':
      navigateToHome();
      return;
    case 'price_target_change':
    case 'analyst_rating_change':
    case 'institutional_ownership_change':
      if (ticker) {
        navigateToCompanyProfile(ticker);
      }
      return;
    default:
      break;
  }

  if (alertId) {
    navigateToAlertDetail(alertId, ticker ?? undefined);
    return;
  }
  if (ticker) {
    navigateToCompanyProfile(ticker);
  }
}

export function PushNotificationHandler() {
  const { isAuthenticated, isEmailVerified } = useAuth();

  useEffect(() => {
    if (!isAuthenticated || !isEmailVerified) {
      return;
    }
    void syncPushTokensWithBackend();
  }, [isAuthenticated, isEmailVerified]);

  useEffect(() => {
    const subscription = Notifications.addNotificationResponseReceivedListener(
      (response) => {
        const data = response.notification.request.content.data as Record<string, unknown>;
        handleNotificationData(data);
      }
    );
    return () => subscription.remove();
  }, []);

  useEffect(() => {
    void Notifications.getLastNotificationResponseAsync().then((response) => {
      if (!response) return;
      const data = response.notification.request.content.data as Record<string, unknown>;
      handleNotificationData(data);
    });
  }, []);

  return null;
}
