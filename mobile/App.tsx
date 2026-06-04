import React from 'react';
import { StatusBar } from 'expo-status-bar';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { KeyboardProvider } from 'react-native-keyboard-controller';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { AuthProvider } from './context/AuthContext';
import { colors } from './constants/theme';
import { AppNavigator } from './navigation/AppNavigator';
import { EmailVerificationDeepLinkHandler } from './components/EmailVerificationDeepLinkHandler';
import { PasswordResetDeepLinkHandler } from './components/PasswordResetDeepLinkHandler';
import { PushNotificationHandler } from './components/PushNotificationHandler';

export default function App() {
  return (
    <GestureHandlerRootView style={{ flex: 1, backgroundColor: colors.primaryDark }}>
      <SafeAreaProvider>
        <KeyboardProvider>
          <AuthProvider>
            <EmailVerificationDeepLinkHandler />
            <PasswordResetDeepLinkHandler />
            <PushNotificationHandler />
            <AppNavigator />
            <StatusBar style="light" backgroundColor={colors.primaryDark} />
          </AuthProvider>
        </KeyboardProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
