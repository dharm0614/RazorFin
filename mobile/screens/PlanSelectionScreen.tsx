import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { subscriptions } from '../api/client';
import { PRIVACY_URL, TERMS_URL } from '../config';
import { PressableScale } from '../components/ui/PressableScale';
import { IAP_PRODUCTS } from '../config/iap';
import { useAuth } from '../context/AuthContext';
import { afterSubscriptionActivated, useTrial } from '../context/TrialContext';
import { navigationRef } from '../navigation/navigationRef';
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
import { fontSize, isIPad } from '../utils/responsive';

type Props = NativeStackScreenProps<RootStackParamList, 'PlanSelection'>;

type PlanKey = 'gold' | 'platinum';

const PLANS: Array<{
  key: PlanKey;
  productId: string;
  name: string;
  displayName: string;
  price: string;
  subscriptionDetail: string;
  features: string[];
  badge?: string;
}> = [
  {
    key: 'gold',
    productId: IAP_PRODUCTS.GOLD_MONTHLY,
    name: 'Gold',
    displayName: 'RazorFin Gold',
    price: '$19.99',
    subscriptionDetail: 'RazorFin Gold · $19.99/month · 14-day free trial',
    features: [
      'Monitor up to 15 companies',
      'Real-time SEC filing alerts',
      'AI chat with filing context',
      'Pre-earnings briefs',
      'Insider activity tracking',
    ],
  },
  {
    key: 'platinum',
    productId: IAP_PRODUCTS.PLATINUM_MONTHLY,
    name: 'Platinum',
    displayName: 'RazorFin Platinum',
    price: '$49.99',
    subscriptionDetail: 'RazorFin Platinum · $49.99/month · 14-day free trial',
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
  'Cancel anytime in Settings or Apple ID subscriptions before day 14.',
  'Subscriptions auto-renew monthly unless cancelled.',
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
    setLoadingPlan(null);
    if (fromOnboarding && user?.email) {
      await setOnboardingCompleted(user.email);
      emitOnboardingCompleted();
    }
    if (navigationRef.isReady()) {
      navigationRef.reset({
        index: 0,
        routes: [{ name: 'Main' }],
      });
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
          setLoadingPlan(null);
          try {
            await subscriptions.verifyAppleReceipt(receipt, productId);
            await afterSubscriptionActivated(refreshUser, completeTrialAndResume);
            setErrorMessage(null);
            await finishAndExit();
          } catch (error) {
            console.log('Purchase verification error:', error);
            setErrorMessage(null);
            await finishAndExit();
          }
        },
        (error) => {
          setLoadingPlan(null);
          if (!error.includes('USER_CANCELED')) {
            setErrorMessage('Something went wrong. Please try again.');
          }
        },
        () => {
          setLoadingPlan(null);
        }
      );
    })();
  }, [completeTrialAndResume, finishAndExit, refreshUser]);

  const onStartTrial = async (plan: PlanKey, productId: string) => {
    setErrorMessage(null);
    setLoadingPlan(plan);

    if (__DEV__) {
      setLoadingPlan(null);
      Alert.alert(
        'Dev Mode',
        'Purchase simulated. In production this triggers Apple payment sheet.',
        [{ text: 'Continue', onPress: () => void finishAndExit() }]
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
        await finishAndExit();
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
        <View style={styles.contentWrap}>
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

                <Text style={styles.subscriptionDetail}>{plan.subscriptionDetail}</Text>

                <View style={styles.legalLinks}>
                  <TouchableOpacity
                    onPress={() => void Linking.openURL(TERMS_URL)}
                    activeOpacity={0.7}
                  >
                    <Text style={styles.legalLinkText}>Terms of Service</Text>
                  </TouchableOpacity>
                  <Text style={styles.legalDivider}>·</Text>
                  <TouchableOpacity
                    onPress={() => void Linking.openURL(PRIVACY_URL)}
                    activeOpacity={0.7}
                  >
                    <Text style={styles.legalLinkText}>Privacy Policy</Text>
                  </TouchableOpacity>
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
        </View>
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
    fontSize: fontSize.medium,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  scroll: {
    paddingHorizontal: isIPad ? 60 : spacing.xl,
  },
  contentWrap: {
    maxWidth: isIPad ? 600 : undefined,
    alignSelf: 'center',
    width: '100%',
  },
  heading: {
    fontSize: fontSize.large,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  subheading: {
    ...typography.body,
    color: colors.textSecondary,
    marginBottom: spacing.lg,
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
    fontSize: fontSize.xs,
    fontWeight: '700',
    color: colors.white,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
  },
  planName: {
    fontSize: fontSize.title,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  planPrice: {
    fontSize: fontSize.large,
    fontWeight: '700',
    color: colors.primaryDark,
    marginBottom: spacing.md,
  },
  planPeriod: {
    fontSize: fontSize.small,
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
    fontSize: fontSize.body,
    color: colors.textPrimary,
    lineHeight: 22,
  },
  subscriptionDetail: {
    fontSize: fontSize.small,
    fontWeight: '600',
    color: colors.textPrimary,
    textAlign: 'center',
    marginBottom: spacing.sm,
  },
  legalLinks: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 20,
    marginTop: 12,
    marginBottom: 8,
    paddingHorizontal: 24,
  },
  legalLinkText: {
    color: '#3B82F6',
    fontSize: fontSize.small,
    textDecorationLine: 'underline',
  },
  legalDivider: {
    color: '#4B5563',
    fontSize: fontSize.small,
  },
  trialBtn: {
    height: 48,
    borderRadius: 12,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
  },
  trialBtnText: {
    fontSize: fontSize.medium,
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
