import AsyncStorage from '@react-native-async-storage/async-storage';

const KEY_PREFIX = 'razorfin_plaid_banner_dismissed:';

export async function isPlaidBannerDismissed(email: string): Promise<boolean> {
  try {
    const v = await AsyncStorage.getItem(`${KEY_PREFIX}${email.toLowerCase()}`);
    return v === '1';
  } catch {
    return false;
  }
}

export async function setPlaidBannerDismissed(email: string): Promise<void> {
  await AsyncStorage.setItem(`${KEY_PREFIX}${email.toLowerCase()}`, '1');
}
