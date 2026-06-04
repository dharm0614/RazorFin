import React from 'react';
import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { screenTransition } from '../constants/theme';
import { OnboardingIntroCarouselScreen } from '../screens/onboarding/OnboardingIntroCarouselScreen';
import type { OnboardingStackParamList } from './types';

const Stack = createNativeStackNavigator<OnboardingStackParamList>();

export function OnboardingNavigator() {
  return (
    <Stack.Navigator
      screenOptions={{ ...screenTransition, headerShown: false }}
      initialRouteName="OnboardingIntro"
    >
      <Stack.Screen name="OnboardingIntro" component={OnboardingIntroCarouselScreen} />
    </Stack.Navigator>
  );
}
