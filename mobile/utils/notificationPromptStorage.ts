import AsyncStorage from '@react-native-async-storage/async-storage';

const LEGACY_KEY = 'notifications_prompt_shown';

function promptKey(email: string): string {
  return `notifications_prompt_shown:${email.trim().toLowerCase()}`;
}

export async function hasSeenNotificationsPrompt(email: string | null | undefined): Promise<boolean> {
  if (!email?.trim()) {
    return true;
  }
  const key = promptKey(email);
  const value = await AsyncStorage.getItem(key);
  if (value === 'true') {
    return true;
  }
  // Ignore legacy device-wide flag — each account gets its own prompt.
  return false;
}

export async function markNotificationsPromptShown(email: string): Promise<void> {
  await AsyncStorage.setItem(promptKey(email), 'true');
}

/** Reset so a fresh signup on this device sees the prompt again. */
export async function clearNotificationsPromptForUser(email: string): Promise<void> {
  await AsyncStorage.removeItem(promptKey(email));
}

/** Clear legacy global key so it never blocks new accounts on this device. */
export async function clearLegacyNotificationsPromptFlag(): Promise<void> {
  await AsyncStorage.removeItem(LEGACY_KEY);
}
