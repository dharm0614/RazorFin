import React, { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Animated, StyleSheet, Text, View } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { ONBOARDING_SYNC_MESSAGES } from '../../constants/onboardingDemo';
import { colors, spacing, typography } from '../../constants/theme';
import { useAuth } from '../../context/AuthContext';
import { useOnboardingFlow } from '../../context/OnboardingFlowContext';
import { usePlaidLink } from '../../hooks/usePlaidLink';
import type { OnboardingStackParamList } from '../../navigation/types';
import { loadOnboardingPortfolio } from '../../utils/onboardingData';

type Props = NativeStackScreenProps<OnboardingStackParamList, 'OnboardingSyncLoading'>;

const MESSAGE_DELAY_MS = 1500;

export function OnboardingSyncLoadingScreen({ route, navigation }: Props) {
  const { mode } = route.params;
  const insets = useSafeAreaInsets();
  const { setSession } = useOnboardingFlow();
  const { refreshUser } = useAuth();
  const { openPlaidLink } = usePlaidLink();
  const [visibleCount, setVisibleCount] = useState(0);
  const [dataReady, setDataReady] = useState(false);
  const fadeAnims = useRef(ONBOARDING_SYNC_MESSAGES.map(() => new Animated.Value(0))).current;
  const startedRef = useRef(false);

  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;

    let cancelled = false;

    (async () => {
      if (mode === 'plaid') {
        const connected = await openPlaidLink();
        if (cancelled) return;
        if (!connected) {
          navigation.goBack();
          return;
        }
        await refreshUser().catch(() => undefined);
      }

      loadOnboardingPortfolio(mode)
        .then((data) => {
          if (cancelled) return;
          setSession(data);
          setDataReady(true);
        })
        .catch(() => {
          if (cancelled) return;
          loadOnboardingPortfolio('demo').then((data) => {
            if (!cancelled) {
              setSession(data);
              setDataReady(true);
            }
          });
        });
    })();

    return () => {
      cancelled = true;
    };
  }, [mode, navigation, openPlaidLink, refreshUser, setSession]);

  useEffect(() => {
    const timers: ReturnType<typeof setTimeout>[] = [];

    ONBOARDING_SYNC_MESSAGES.forEach((_, index) => {
      const timer = setTimeout(() => {
        setVisibleCount(index + 1);
        Animated.timing(fadeAnims[index], {
          toValue: 1,
          duration: 400,
          useNativeDriver: true,
        }).start();
      }, index * MESSAGE_DELAY_MS);
      timers.push(timer);
    });

    return () => timers.forEach(clearTimeout);
  }, [fadeAnims]);

  useEffect(() => {
    if (!dataReady || visibleCount < ONBOARDING_SYNC_MESSAGES.length) return;

    const timer = setTimeout(() => {
      navigation.replace('OnboardingPortfolioReveal');
    }, 600);

    return () => clearTimeout(timer);
  }, [dataReady, visibleCount, navigation]);

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing['4xl'] }]}>
      <ActivityIndicator size="large" color={colors.accentGreen} style={styles.spinner} />

      <View style={styles.messages}>
        {ONBOARDING_SYNC_MESSAGES.map((message, index) => {
          if (index >= visibleCount) return null;
          return (
            <Animated.View key={message} style={{ opacity: fadeAnims[index] }}>
              <Text style={styles.message}>{message}</Text>
            </Animated.View>
          );
        })}
      </View>

      {visibleCount === 0 && (
        <Text style={styles.hint}>
          {mode === 'plaid' ? 'Connecting to your brokerage…' : 'Loading demo portfolio…'}
        </Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
    paddingHorizontal: spacing.xl,
  },
  spinner: {
    marginBottom: spacing['2xl'],
  },
  messages: {
    gap: spacing.md,
  },
  message: {
    ...typography.body,
    fontSize: 17,
    color: colors.textPrimary,
    fontWeight: '500',
  },
  hint: {
    marginTop: spacing.lg,
    fontSize: 14,
    color: colors.textTertiary,
  },
});
