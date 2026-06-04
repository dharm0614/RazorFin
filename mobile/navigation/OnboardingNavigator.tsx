import React from 'react';
import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { OnboardingFlowProvider } from '../context/OnboardingFlowContext';
import { screenTransition } from '../constants/theme';
import { OnboardingIntroCarouselScreen } from '../screens/onboarding/OnboardingIntroCarouselScreen';
import { OnboardingPortfolioRevealScreen } from '../screens/onboarding/OnboardingPortfolioRevealScreen';
import { OnboardingReceiptsPreviewScreen } from '../screens/onboarding/OnboardingReceiptsPreviewScreen';
import { OnboardingSyncLoadingScreen } from '../screens/onboarding/OnboardingSyncLoadingScreen';
import { OnboardingWelcomeScreen } from '../screens/onboarding/OnboardingWelcomeScreen';
import type { OnboardingStackParamList } from './types';

const Stack = createNativeStackNavigator<OnboardingStackParamList>();

export function OnboardingNavigator() {
  return (
    <OnboardingFlowProvider>
      <Stack.Navigator
        screenOptions={{ ...screenTransition, headerShown: false }}
        initialRouteName="OnboardingIntro"
      >
        <Stack.Screen name="OnboardingIntro" component={OnboardingIntroCarouselScreen} />
        <Stack.Screen name="OnboardingWelcome" component={OnboardingWelcomeScreen} />
        <Stack.Screen name="OnboardingSyncLoading" component={OnboardingSyncLoadingScreen} />
        <Stack.Screen name="OnboardingPortfolioReveal" component={OnboardingPortfolioRevealScreen} />
        <Stack.Screen name="OnboardingReceiptsPreview" component={OnboardingReceiptsPreviewScreen} />
      </Stack.Navigator>
    </OnboardingFlowProvider>
  );
}
