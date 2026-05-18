import AsyncStorage from '@react-native-async-storage/async-storage';

const MANUAL_SETUP_KEY = 'portfolio_manual_setup_completed';

export async function isManualPortfolioSetup(): Promise<boolean> {
  const value = await AsyncStorage.getItem(MANUAL_SETUP_KEY);
  return value === 'true';
}

export async function setManualPortfolioSetup(): Promise<void> {
  await AsyncStorage.setItem(MANUAL_SETUP_KEY, 'true');
}

export async function clearManualPortfolioSetup(): Promise<void> {
  await AsyncStorage.removeItem(MANUAL_SETUP_KEY);
}
