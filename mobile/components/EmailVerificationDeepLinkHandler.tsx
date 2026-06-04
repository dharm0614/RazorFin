import { useEffect } from 'react';
import { Linking } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { EMAIL_VERIFIED_DEEP_LINK } from '../utils/reviewer';

function isEmailVerifiedDeepLink(url: string): boolean {
  const lower = url.trim().toLowerCase();
  if (lower.startsWith(EMAIL_VERIFIED_DEEP_LINK.toLowerCase())) {
    return true;
  }
  return lower.startsWith('razorfin:') && lower.includes('email-verified');
}

/**
 * Refreshes auth when the user returns from the Safari verification success page.
 * Uses React Native Linking (no native rebuild required for expo-linking).
 */
export function EmailVerificationDeepLinkHandler() {
  const { refreshUser, isAuthenticated } = useAuth();

  useEffect(() => {
    if (!isAuthenticated) {
      return;
    }

    const handleUrl = (url: string) => {
      if (!isEmailVerifiedDeepLink(url)) {
        return;
      }
      void refreshUser();
    };

    void Linking.getInitialURL().then((url) => {
      if (url) {
        handleUrl(url);
      }
    });

    const subscription = Linking.addEventListener('url', ({ url }) => {
      handleUrl(url);
    });

    return () => subscription.remove();
  }, [isAuthenticated, refreshUser]);

  return null;
}
