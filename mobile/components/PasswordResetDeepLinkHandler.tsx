import { useEffect } from 'react';
import { Linking } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { navigateToResetPassword } from '../navigation/navigationRef';
import { isPasswordResetDeepLink, parsePasswordResetToken } from '../utils/passwordResetDeepLink';

/**
 * Opens ResetPassword when the user taps the reset link in email (via Safari landing page).
 */
export function PasswordResetDeepLinkHandler() {
  const { logout } = useAuth();

  useEffect(() => {
    const handleUrl = (url: string) => {
      if (!isPasswordResetDeepLink(url)) {
        return;
      }
      const token = parsePasswordResetToken(url);
      if (!token) {
        return;
      }
      void (async () => {
        await logout();
        requestAnimationFrame(() => {
          navigateToResetPassword(token);
        });
      })();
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
  }, [logout]);

  return null;
}
