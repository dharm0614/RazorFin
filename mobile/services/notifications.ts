import Constants from 'expo-constants';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

import { APP_VERSION } from '../config';
import { auth } from '../api/client';

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});

export type PushRegistrationResult = {
  expoToken: string | null;
  deviceToken: string | null;
  platform: 'iOS' | 'Android';
};

export async function registerForPushNotificationsAsync(): Promise<PushRegistrationResult | null> {
  if (!Device.isDevice) {
    return null;
  }

  const platform: 'iOS' | 'Android' = Platform.OS === 'ios' ? 'iOS' : 'Android';

  const { status: existingStatus } = await Notifications.getPermissionsAsync();
  let finalStatus = existingStatus;
  if (existingStatus !== 'granted') {
    const { status } = await Notifications.requestPermissionsAsync();
    finalStatus = status;
  }
  if (finalStatus !== 'granted') {
    return null;
  }

  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('default', {
      name: 'RazorFin Alerts',
      importance: Notifications.AndroidImportance.MAX,
      vibrationPattern: [0, 250, 250, 250],
    });
  }

  let expoToken: string | null = null;
  const projectId =
    Constants.expoConfig?.extra?.eas?.projectId ??
    Constants.easConfig?.projectId;

  if (projectId) {
    try {
      const expo = await Notifications.getExpoPushTokenAsync({ projectId });
      expoToken = expo.data;
    } catch {
      expoToken = null;
    }
  }

  let deviceToken: string | null = null;
  try {
    const native = await Notifications.getDevicePushTokenAsync();
    deviceToken = native.data;
  } catch {
    deviceToken = null;
  }

  if (!deviceToken && !expoToken) {
    return null;
  }

  return {
    expoToken,
    deviceToken,
    platform,
  };
}

export async function syncPushTokensWithBackend(): Promise<void> {
  const registration = await registerForPushNotificationsAsync();
  if (!registration?.deviceToken) {
    return;
  }

  await auth.registerDevice({
    expo_token: registration.expoToken ?? registration.deviceToken,
    device_token: registration.deviceToken,
    platform: registration.platform,
    app_version: APP_VERSION,
  });
}
