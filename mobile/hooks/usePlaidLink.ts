import { useCallback, useState } from 'react';
import { Alert } from 'react-native';
import { create, open } from 'react-native-plaid-link-sdk';

import { plaid as plaidApi } from '../api/client';
import { clearManualPortfolioSetup } from '../utils/portfolioSetupStorage';

export function usePlaidLink() {
  const [linking, setLinking] = useState(false);

  const openPlaidLink = useCallback(async (): Promise<boolean> => {
    setLinking(true);
    try {
      const { link_token } = await plaidApi.createLinkToken();
      await create({ token: link_token });

      return await new Promise<boolean>((resolve) => {
        open({
          onSuccess: async (success) => {
            try {
              await plaidApi.exchangePublicToken(success.publicToken);
              await clearManualPortfolioSetup();
              resolve(true);
            } catch {
              Alert.alert(
                'Connection failed',
                'We could not sync your portfolio. Please try again.'
              );
              resolve(false);
            }
          },
          onExit: () => resolve(false),
        });
      });
    } catch {
      Alert.alert(
        'Unable to start Plaid',
        'Check your connection and try again. Plaid may be unavailable in this build.'
      );
      return false;
    } finally {
      setLinking(false);
    }
  }, []);

  return { openPlaidLink, linking };
}
