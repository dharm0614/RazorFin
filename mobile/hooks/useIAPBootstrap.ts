import { useEffect, useRef } from 'react';
import { Platform } from 'react-native';

import { subscriptions } from '../api/client';
import { initIAP, processPendingPurchases } from '../services/iap';
import { useAuth } from '../context/AuthContext';

/** Initialize StoreKit and reconcile any unacknowledged transactions after login. */
export function useIAPBootstrap() {
  const { isAuthenticated, isEmailVerified, refreshUser } = useAuth();
  const ranRef = useRef(false);

  useEffect(() => {
    if (Platform.OS !== 'ios' || !isAuthenticated || !isEmailVerified || ranRef.current) {
      return;
    }

    ranRef.current = true;
    let cancelled = false;

    void (async () => {
      await initIAP();
      if (cancelled) {
        return;
      }

      await processPendingPurchases(async (receipt, productId) => {
        await subscriptions.verifyAppleReceipt(receipt, productId);
        await refreshUser();
      });
    })();

    return () => {
      cancelled = true;
    };
  }, [isAuthenticated, isEmailVerified, refreshUser]);
}
