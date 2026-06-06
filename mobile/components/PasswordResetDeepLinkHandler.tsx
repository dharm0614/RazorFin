import { useEffect } from 'react';
import { Linking } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { navigateToLogin, navigateToResetPassword } from '../navigation/navigationRef';
import { LOGIN_DEEP_LINK } from '../utils/reviewer';
import { isPasswordResetDeepLink, parsePasswordResetToken } from '../utils/passwordResetDeepLink';

function isLoginDeepLink(url: string): boolean {
  const trimmed = url.trim().toLowerCase();
  return trimmed === LOGIN_DEEP_LINK.toLowerCase() || trimmed.startsWith(`${LOGIN_DEEP_LINK.toLowerCase()}?`);
}

/**
 * Opens Login or ResetPassword when the user returns from password reset in the browser.
 */
export function PasswordResetDeepLinkHandler() {
  const { logout } = useAuth();

  useEffect(() => {
    const handleUrl = (url: string) => {
      if (isLoginDeepLink(url)) {
        void (async () => {
          await logout();
          requestAnimationFrame(() => {
            navigateToLogin();
          });
        })();
        return;
      }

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
