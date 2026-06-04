import { useEffect } from 'react';
import * as Notifications from 'expo-notifications';

import { useAuth } from '../context/AuthContext';
import {
  navigateToAlertDetail,
  navigateToCompanyProfile,
  navigateToEarningsBrief,
} from '../navigation/navigationRef';
import { syncPushTokensWithBackend } from '../services/notifications';

function handleNotificationData(data: Record<string, unknown>) {
  const type = typeof data.type === 'string' ? data.type : null;
  const alertId = typeof data.alert_id === 'string' ? data.alert_id : null;
  const ticker = typeof data.ticker === 'string' ? data.ticker : null;

  if (type === 'earnings_brief' && ticker) {
    navigateToEarningsBrief(ticker);
    return;
  }
  if (type === 'filing_alert' && ticker) {
    navigateToCompanyProfile(ticker);
    return;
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
