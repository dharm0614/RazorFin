import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { OnboardingStepHeader } from '../../components/onboarding/OnboardingStepHeader';
import { PressableScale } from '../../components/ui/PressableScale';
import { colors, spacing, typography } from '../../constants/theme';
import { useAuth } from '../../context/AuthContext';
import type { OnboardingStackParamList } from '../../navigation/types';

type Props = NativeStackScreenProps<OnboardingStackParamList, 'OnboardingWelcome'>;

export function OnboardingWelcomeScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { user } = useAuth();
  const firstName = user?.first_name?.trim() || 'there';

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing['3xl'] }]}>
      <View style={styles.content}>
        <OnboardingStepHeader step={2} title="Connect your portfolio" />
        <Text style={styles.greeting}>Welcome, {firstName}</Text>
        <Text style={styles.subtitle}>
          Connect your brokerage and we will show you what changed in the companies you own.
        </Text>
      </View>

      <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.xl }]}>
        <PressableScale
          style={styles.primaryBtn}
          onPress={() => navigation.navigate('OnboardingSyncLoading', { mode: 'plaid' })}
        >
          <Text style={styles.primaryBtnText}>Connect Brokerage using Plaid</Text>
        </PressableScale>

        <PressableScale
          style={styles.secondaryBtn}
          onPress={() => navigation.navigate('OnboardingSyncLoading', { mode: 'demo' })}
        >
          <Text style={styles.secondaryText}>Explore without connecting</Text>
        </PressableScale>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
    paddingHorizontal: spacing.xl,
  },
  content: {
    flex: 1,
    justifyContent: 'center',
  },
  greeting: {
    fontSize: 32,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.lg,
    letterSpacing: -0.5,
  },
  subtitle: {
    ...typography.body,
    fontSize: 18,
    lineHeight: 28,
    color: colors.textSecondary,
  },
  footer: {
    gap: spacing.lg,
  },
  primaryBtn: {
    height: 56,
    borderRadius: 14,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primaryBtnText: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.white,
  },
  secondaryBtn: {
    alignItems: 'center',
    paddingVertical: spacing.sm,
  },
  secondaryText: {
    fontSize: 14,
    color: colors.textTertiary,
    fontWeight: '500',
  },
});
