import AsyncStorage from '@react-native-async-storage/async-storage';

/** Legacy device-wide key (pre per-user scoping). */
export const ONBOARDING_STORAGE_KEY = 'onboarding_completed';

function scopedKey(userEmail: string): string {
  return `${ONBOARDING_STORAGE_KEY}:${userEmail.toLowerCase()}`;
}

export async function isOnboardingCompleted(userEmail: string): Promise<boolean> {
  try {
    const value = await AsyncStorage.getItem(scopedKey(userEmail));
    return value === 'true';
  } catch {
    return false;
  }
}

export async function setOnboardingCompleted(userEmail: string): Promise<void> {
  await AsyncStorage.setItem(scopedKey(userEmail), 'true');
}

/** Call after registration so the user always sees the full onboarding flow. */
export async function clearOnboardingCompleted(userEmail: string): Promise<void> {
  try {
    await AsyncStorage.removeItem(scopedKey(userEmail));
    await AsyncStorage.removeItem(ONBOARDING_STORAGE_KEY);
  } catch {
    // Best-effort — onboarding will still show if key is missing.
  }
}
