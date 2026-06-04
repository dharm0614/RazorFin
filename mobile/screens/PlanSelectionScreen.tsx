import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { subscriptions } from '../api/client';
import { PressableScale } from '../components/ui/PressableScale';
import { IAP_PRODUCTS } from '../config/iap';
import { useAuth } from '../context/AuthContext';
import { afterSubscriptionActivated, useTrial } from '../context/TrialContext';
import { isBypassAccountEmail } from '../utils/reviewer';
import { hasActiveSubscription } from '../utils/subscription';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import {
  IAP_RESPONSE_OK,
  initIAP,
  loadProducts,
  purchaseProduct,
  restorePurchases,
  setPurchaseListener,
} from '../services/iap';
import { setOnboardingCompleted } from '../utils/onboardingStorage';
import { emitOnboardingCompleted } from '../utils/onboardingGate';

type Props = NativeStackScreenProps<RootStackParamList, 'PlanSelection'>;

type PlanKey = 'gold' | 'platinum';

const PLANS: Array<{
  key: PlanKey;
  productId: string;
  name: string;
  price: string;
  features: string[];
  badge?: string;
}> = [
  {
    key: 'gold',
    productId: IAP_PRODUCTS.GOLD_MONTHLY,
    name: 'Gold',
    price: '$19.99',
    features: [
      'Monitor up to 15 companies',
      'Real-time SEC filing alerts',
      'AI chat with filing context',
      'Pre-earnings briefs',
      'Insider activity tracking',
      '14-day free trial',
    ],
  },
  {
    key: 'platinum',
    productId: IAP_PRODUCTS.PLATINUM_MONTHLY,
    name: 'Platinum',
    price: '$49.99',
    badge: 'Most Popular',
    features: [
      'Unlimited companies',
      'Everything in Gold',
      'Unlimited AI queries',
      'Decision support analysis',
      'Priority processing',
    ],
  },
];

const TRUST_LINES = [
  '14-day free trial. No charge today.',
  'Cancel anytime in Settings before day 14.',
  'We remind you on day 12.',
];

export function PlanSelectionScreen({ route, navigation }: Props) {
  const { fromOnboarding = false } = route.params ?? {};
  const insets = useSafeAreaInsets();
  const { user, userProfile, refreshUser } = useAuth();
  const { completeTrialAndResume } = useTrial();
  const [loadingPlan, setLoadingPlan] = useState<PlanKey | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [restoring, setRestoring] = useState(false);
  const listenerSetRef = useRef(false);

  const finishAndExit = useCallback(async () => {
    if (fromOnboarding && user?.email) {
      await setOnboardingCompleted(user.email);
      emitOnboardingCompleted();
      return;
    }
    navigation.goBack();
  }, [fromOnboarding, navigation, user?.email]);

  useEffect(() => {
    if (user && (isBypassAccountEmail(user.email) || hasActiveSubscription(user, userProfile))) {
      void finishAndExit();
    }
  }, [user, userProfile, finishAndExit]);

  useEffect(() => {
    if (listenerSetRef.current) {
      return;
    }
    listenerSetRef.current = true;

    void (async () => {
      await initIAP();
      await loadProducts();

      setPurchaseListener(
        async (receipt: string, productId: string) => {
          try {
            await subscriptions.verifyAppleReceipt(receipt, productId);
            await afterSubscriptionActivated(refreshUser, completeTrialAndResume);
            setLoadingPlan(null);
            setErrorMessage(null);
            await finishAndExit();
          } catch {
            setLoadingPlan(null);
            setErrorMessage('Something went wrong. Please try again.');
          }
        },
        () => {
          setLoadingPlan(null);
          setErrorMessage('Something went wrong. Please try again.');
        },
        () => {
          setLoadingPlan(null);
        }
      );
    })();
  }, [completeTrialAndResume, finishAndExit, refreshUser]);

  const navigateToHome = useCallback(async () => {
    setLoadingPlan(null);
    await finishAndExit();
  }, [finishAndExit]);

  const onStartTrial = async (plan: PlanKey, productId: string) => {
    setErrorMessage(null);
    setLoadingPlan(plan);

    if (__DEV__) {
      Alert.alert(
        'Dev Mode',
        'Purchase simulated. In production this triggers Apple payment sheet.',
        [{ text: 'Continue', onPress: () => void navigateToHome() }]
      );
      return;
    }

    try {
      await purchaseProduct(productId);
    } catch {
      setLoadingPlan(null);
      setErrorMessage('Something went wrong. Please try again.');
    }
  };

  const onRestore = async () => {
    setRestoring(true);
    setErrorMessage(null);
    try {
      const { responseCode, results } = await restorePurchases();
      if (responseCode !== IAP_RESPONSE_OK || !results?.length) {
        Alert.alert('Restore', 'No purchases to restore.');
        return;
      }

      let restored = false;
      for (const purchase of results) {
        const receipt = purchase.transactionReceipt;
        const productId = purchase.productId;
        if (!receipt || !productId) {
          continue;
        }
        await subscriptions.verifyAppleReceipt(receipt, productId);
        restored = true;
      }

      if (restored) {
        await refreshUser();
        Alert.alert('Restore', 'Purchases restored.');
      } else {
        Alert.alert('Restore', 'No purchases to restore.');
      }
    } catch {
      setErrorMessage('Something went wrong. Please try again.');
    } finally {
      setRestoring(false);
    }
  };

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.sm }]}>
      {!fromOnboarding ? (
        <View style={styles.header}>
          <PressableScale onPress={() => navigation.goBack()} style={styles.backBtn}>
            <Ionicons name="chevron-back" size={24} color={colors.textPrimary} />
          </PressableScale>
          <Text style={styles.headerTitle}>Start your free trial</Text>
          <View style={styles.backBtn} />
        </View>
      ) : null}
      <ScrollView
        contentContainerStyle={[styles.scroll, { paddingBottom: insets.bottom + spacing['3xl'] }]}
        showsVerticalScrollIndicator={false}
      >
        <Text style={styles.heading}>Choose your plan</Text>
        <Text style={styles.subheading}>Start with a 14-day free trial</Text>

        <View style={styles.planRow}>
          {PLANS.map((plan) => (
            <View
              key={plan.key}
              style={[
                styles.planCard,
                plan.key === 'platinum' && styles.planCardFeatured,
              ]}
            >
              {plan.badge ? (
                <View style={styles.badge}>
                  <Text style={styles.badgeText}>{plan.badge}</Text>
                </View>
              ) : null}

              <Text style={styles.planName}>{plan.name}</Text>
              <Text style={styles.planPrice}>
                {plan.price}
                <Text style={styles.planPeriod}>/month</Text>
              </Text>

              <View style={styles.featureList}>
                {plan.features.map((feature) => (
                  <View key={feature} style={styles.featureRow}>
                    <Ionicons name="checkmark-circle" size={16} color={colors.accentGreen} />
                    <Text style={styles.featureText}>{feature}</Text>
                  </View>
                ))}
              </View>

              <PressableScale
                style={styles.trialBtn}
                onPress={() => onStartTrial(plan.key, plan.productId)}
                disabled={loadingPlan !== null || restoring}
              >
                {loadingPlan === plan.key ? (
                  <ActivityIndicator color={colors.white} />
                ) : (
                  <Text style={styles.trialBtnText}>Start Free Trial</Text>
                )}
              </PressableScale>
            </View>
          ))}
        </View>

        <View style={styles.trustBlock}>
          {TRUST_LINES.map((line) => (
            <Text key={line} style={styles.trustLine}>
              {line}
            </Text>
          ))}
        </View>

        {errorMessage ? <Text style={styles.errorText}>{errorMessage}</Text> : null}

        <PressableScale
          style={styles.restoreBtn}
          onPress={onRestore}
          disabled={loadingPlan !== null || restoring}
        >
          {restoring ? (
            <ActivityIndicator color={colors.textTertiary} size="small" />
          ) : (
            <Text style={styles.restoreText}>Restore Purchases</Text>
          )}
        </PressableScale>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.sm,
    paddingBottom: spacing.sm,
  },
  backBtn: {
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    flex: 1,
    textAlign: 'center',
    fontSize: 17,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  scroll: {
    paddingHorizontal: spacing.xl,
  },
  heading: {
    fontSize: 28,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  subheading: {
    ...typography.body,
    color: colors.textSecondary,
    marginBottom: spacing['2xl'],
  },
  planRow: {
    gap: spacing.base,
  },
  planCard: {
    borderWidth: 1,
    borderColor: colors.borderLight,
    borderRadius: radius.lg,
    padding: spacing.lg,
    backgroundColor: colors.background,
    marginBottom: spacing.base,
  },
  planCardFeatured: {
    borderColor: colors.accentGreen,
    borderWidth: 2,
  },
  badge: {
    alignSelf: 'flex-start',
    backgroundColor: colors.primaryDark,
    borderRadius: radius.full,
    paddingHorizontal: spacing.sm,
    paddingVertical: 4,
    marginBottom: spacing.sm,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.white,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
  },
  planName: {
    fontSize: 22,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  planPrice: {
    fontSize: 24,
    fontWeight: '700',
    color: colors.primaryDark,
    marginBottom: spacing.md,
  },
  planPeriod: {
    fontSize: 14,
    fontWeight: '500',
    color: colors.textSecondary,
  },
  featureList: {
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  featureRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  featureText: {
    flex: 1,
    fontSize: 14,
    color: colors.textPrimary,
    lineHeight: 20,
  },
  trialBtn: {
    height: 48,
    borderRadius: 12,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
  },
  trialBtnText: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.white,
  },
  trustBlock: {
    marginTop: spacing.lg,
    gap: spacing.xs,
  },
  trustLine: {
    ...typography.caption,
    color: colors.textTertiary,
    textAlign: 'center',
  },
  errorText: {
    ...typography.caption,
    color: colors.danger,
    textAlign: 'center',
    marginTop: spacing.md,
  },
  restoreBtn: {
    alignItems: 'center',
    marginTop: spacing.xl,
    paddingVertical: spacing.sm,
  },
  restoreText: {
    ...typography.caption,
    color: colors.textTertiary,
  },
});
