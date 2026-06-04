import { useEffect } from 'react';
import * as Linking from 'expo-linking';

import { useAuth } from '../context/AuthContext';
import { EMAIL_VERIFIED_DEEP_LINK } from '../utils/reviewer';

function isEmailVerifiedDeepLink(url: string): boolean {
  if (url.startsWith(EMAIL_VERIFIED_DEEP_LINK)) {
    return true;
  }
  const parsed = Linking.parse(url);
  if (parsed.scheme !== 'razorfin') {
    return false;
  }
  const host = (parsed.hostname ?? '').toLowerCase();
  const path = (parsed.path ?? '').replace(/^\/+/, '').toLowerCase();
  return host === 'email-verified' || path === 'email-verified';
}

/**
 * Refreshes auth when the user returns from the Safari verification success page.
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
