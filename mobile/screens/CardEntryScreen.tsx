import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { subscriptions } from '../api/client';
import { PressableScale } from '../components/ui/PressableScale';
import { useAuth } from '../context/AuthContext';
import { afterSubscriptionActivated, useTrial } from '../context/TrialContext';
import { hasActiveSubscription } from '../utils/subscription';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';
import { setOnboardingCompleted } from '../utils/onboardingStorage';
import { emitOnboardingCompleted } from '../utils/onboardingGate';

type Props = NativeStackScreenProps<RootStackParamList, 'CardEntry'>;

const TRUST_BADGES = [
  { icon: 'shield-checkmark' as const, label: 'Bank level encryption' },
  { icon: 'link' as const, label: 'Plaid connected' },
  { icon: 'eye-off' as const, label: 'Never sells your data' },
];

export function CardEntryScreen({ route, navigation }: Props) {
  const { plan, fromOnboarding = false } = route.params;
  const insets = useSafeAreaInsets();
  const { user, userProfile, refreshUser } = useAuth();
  const { completeTrialAndResume } = useTrial();
  const [cardNumber, setCardNumber] = useState('');
  const [expiry, setExpiry] = useState('');
  const [cvc, setCvc] = useState('');
  const [name, setName] = useState('');
  const [loading, setLoading] = useState(false);

  const planLabel = plan === 'platinum' ? 'RazorFin Platinum' : 'RazorFin Gold';
  const planPrice = plan === 'platinum' ? '$120/mo' : '$50/mo';

  const finishAndExit = useCallback(async () => {
    if (fromOnboarding && user?.email) {
      await setOnboardingCompleted(user.email);
      emitOnboardingCompleted();
      return;
    }
    navigation.goBack();
  }, [fromOnboarding, navigation, user?.email]);

  useEffect(() => {
    if (user && hasActiveSubscription(user, userProfile)) {
      void finishAndExit();
    }
  }, [user, userProfile, finishAndExit]);

  const onSubmit = async () => {
    const digits = cardNumber.replace(/\s/g, '');
    if (digits.length < 15 || !expiry.trim() || cvc.length < 3 || !name.trim()) {
      Alert.alert('Missing information', 'Please enter your card details to start the trial.');
      return;
    }
    setLoading(true);
    try {
      const stripePaymentMethodId =
        digits.startsWith('4242') ? 'pm_card_visa' : `pm_card_${digits.slice(-4)}`;
      await subscriptions.create(plan, stripePaymentMethodId);
      await afterSubscriptionActivated(refreshUser, completeTrialAndResume);
      await finishAndExit();
    } catch {
      Alert.alert('Payment failed', 'Could not start your trial. Check your card details and try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.backBtn}>
          <Ionicons name="chevron-back" size={24} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.headerTitle}>Start your free trial</Text>
        <View style={styles.backBtn} />
      </View>

      <ScrollView
        contentContainerStyle={styles.scroll}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <Text style={styles.planHeading}>{planLabel}</Text>
        <Text style={styles.planSub}>
          14-day free trial · {planPrice} after trial
        </Text>

        <View style={styles.trialBullets}>
          <View style={styles.bulletRow}>
            <Ionicons name="checkmark-circle" size={18} color={colors.accentGreen} />
            <Text style={styles.bulletText}>No charge for 14 days</Text>
          </View>
          <View style={styles.bulletRow}>
            <Ionicons name="checkmark-circle" size={18} color={colors.accentGreen} />
            <Text style={styles.bulletText}>Cancel anytime before day 14 with one tap</Text>
          </View>
          <View style={styles.bulletRow}>
            <Ionicons name="checkmark-circle" size={18} color={colors.accentGreen} />
            <Text style={styles.bulletText}>We remind you on day 12</Text>
          </View>
        </View>

        <View style={styles.trustRow}>
          {TRUST_BADGES.map((badge) => (
            <View key={badge.label} style={styles.trustBadge}>
              <Ionicons name={badge.icon} size={16} color={colors.primaryDark} />
              <Text style={styles.trustLabel}>{badge.label}</Text>
            </View>
          ))}
        </View>

        <Text style={styles.label}>Name on card</Text>
        <TextInput
          style={styles.input}
          value={name}
          onChangeText={setName}
          placeholder="Full name"
          placeholderTextColor={colors.textTertiary}
          autoCapitalize="words"
        />

        <Text style={styles.label}>Card number</Text>
        <TextInput
          style={styles.input}
          value={cardNumber}
          onChangeText={setCardNumber}
          placeholder="4242 4242 4242 4242"
          placeholderTextColor={colors.textTertiary}
          keyboardType="number-pad"
          maxLength={19}
        />

        <View style={styles.row}>
          <View style={styles.half}>
            <Text style={styles.label}>Expiry</Text>
            <TextInput
              style={styles.input}
              value={expiry}
              onChangeText={setExpiry}
              placeholder="MM/YY"
              placeholderTextColor={colors.textTertiary}
              keyboardType="number-pad"
              maxLength={5}
            />
          </View>
          <View style={styles.half}>
            <Text style={styles.label}>CVC</Text>
            <TextInput
              style={styles.input}
              value={cvc}
              onChangeText={setCvc}
              placeholder="123"
              placeholderTextColor={colors.textTertiary}
              keyboardType="number-pad"
              maxLength={4}
              secureTextEntry
            />
          </View>
        </View>

        <Text style={styles.secureNote}>
          <Ionicons name="lock-closed" size={12} color={colors.textTertiary} /> Secured by
          Stripe. You will not be charged until your trial ends.
        </Text>

        <PressableScale style={styles.submit} onPress={onSubmit} disabled={loading}>
          {loading ? (
            <ActivityIndicator color={colors.white} />
          ) : (
            <Text style={styles.submitText}>Start Free Trial</Text>
          )}
        </PressableScale>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.sm,
    paddingBottom: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.borderLight,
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
    padding: spacing.xl,
    paddingBottom: spacing['4xl'],
  },
  planHeading: {
    fontSize: 22,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  planSub: {
    ...typography.caption,
    color: colors.textSecondary,
    marginBottom: spacing.lg,
  },
  trialBullets: {
    gap: spacing.sm,
    marginBottom: spacing.lg,
    padding: spacing.md,
    backgroundColor: colors.receiptCurrentBg,
    borderRadius: radius.md,
  },
  bulletRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  bulletText: {
    flex: 1,
    fontSize: 14,
    color: colors.textPrimary,
    lineHeight: 20,
  },
  socialProof: {
    textAlign: 'center',
    fontSize: 14,
    fontWeight: '600',
    color: colors.textSecondary,
    marginBottom: spacing.lg,
  },
  trustRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
    marginBottom: spacing['2xl'],
    justifyContent: 'center',
  },
  trustBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    backgroundColor: colors.backgroundSubtle,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  trustLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  label: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.textSecondary,
    marginBottom: spacing.xs,
  },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    marginBottom: spacing.base,
    ...typography.body,
    backgroundColor: colors.inputBackground,
  },
  row: {
    flexDirection: 'row',
    gap: spacing.md,
  },
  half: { flex: 1 },
  secureNote: {
    fontSize: 12,
    color: colors.textTertiary,
    lineHeight: 18,
    marginBottom: spacing.xl,
  },
  submit: {
    height: 52,
    borderRadius: 14,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
  },
  submitText: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.white,
  },
});
