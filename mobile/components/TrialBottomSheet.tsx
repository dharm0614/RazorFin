import React, { useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { user as userApi } from '../api/client';
import { DARK_PLACEHOLDER, DARK_TEXT_INPUT } from '../constants/textInput';
import { colors, radius, spacing } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import { afterSubscriptionActivated, useTrial } from '../context/TrialContext';
import { navigationRef } from '../navigation/navigationRef';
import { PressableScale } from './ui/PressableScale';

export type TrialPlan = 'gold' | 'platinum';

interface Props {
  visible: boolean;
  selectedPlan: TrialPlan;
  onSelectPlan: (plan: TrialPlan) => void;
  onStartTrial: () => void;
  onSignIn: () => void;
  onDismiss: () => void;
}

export function TrialBottomSheet({
  visible,
  selectedPlan,
  onSelectPlan,
  onStartTrial,
  onSignIn,
  onDismiss,
}: Props) {
  const insets = useSafeAreaInsets();
  const { refreshUser } = useAuth();
  const { completeTrialAndResume } = useTrial();
  const [referralInput, setReferralInput] = useState('');
  const [applyingCode, setApplyingCode] = useState(false);

  const onStartTrialPress = async () => {
    const code = referralInput.trim();
    if (code) {
      setApplyingCode(true);
      try {
        const result = await userApi.applyReferral(code);
        if (result.platinum_access_granted && result.skip_card_entry) {
          onDismiss();
          await afterSubscriptionActivated(refreshUser, completeTrialAndResume);
          if (navigationRef.isReady()) {
            navigationRef.reset({
              index: 0,
              routes: [{ name: 'Main' }],
            });
          }
          Alert.alert(
            'Full Platinum access activated',
            'Welcome to RazorFin.'
          );
          return;
        }
      } catch {
        Alert.alert(
          'Invalid code',
          'That referral code could not be applied. Check the code and try again.'
        );
        setApplyingCode(false);
        return;
      } finally {
        setApplyingCode(false);
      }
    }
    onStartTrial();
  };

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onDismiss}>
      <Pressable style={styles.overlay} onPress={onDismiss}>
        <Pressable
          style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, spacing.xl) }]}
          onPress={(e) => e.stopPropagation()}
        >
          <View style={styles.handle} />

          <Ionicons
            name="lock-closed"
            size={32}
            color={colors.primaryDark}
            style={styles.lockIcon}
          />

          <Text style={styles.headline}>Unlock RazorFin</Text>
          <Text style={styles.subtitle}>
            Start your 14-day free trial to access this feature. No charge until your trial ends.
          </Text>

          <View style={styles.planRow}>
            <PlanCard
              title="RazorFin Gold"
              price="$19.99"
              period="/month"
              selected={selectedPlan === 'gold'}
              onPress={() => onSelectPlan('gold')}
            />
            <PlanCard
              title="RazorFin Platinum"
              price="$49.99"
              period="/month"
              selected={selectedPlan === 'platinum'}
              onPress={() => onSelectPlan('platinum')}
            />
          </View>

          <TextInput
            style={styles.referralInput}
            value={referralInput}
            onChangeText={setReferralInput}
            placeholder="Referral or creator code (optional)"
            placeholderTextColor={DARK_PLACEHOLDER}
            autoCapitalize="none"
            autoCorrect={false}
          />

          <PressableScale
            style={styles.cta}
            onPress={onStartTrialPress}
            disabled={applyingCode}
          >
            {applyingCode ? (
              <ActivityIndicator color={colors.white} />
            ) : (
              <Text style={styles.ctaText}>Start Free Trial</Text>
            )}
          </PressableScale>

          <Text style={styles.disclaimer}>
            Your trial starts today. Cancel anytime before day 14.
          </Text>

          <TouchableOpacity onPress={onSignIn} hitSlop={12}>
            <Text style={styles.signInLink}>Already have a plan? Sign in</Text>
          </TouchableOpacity>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

function PlanCard({
  title,
  price,
  period,
  selected,
  onPress,
}: {
  title: string;
  price: string;
  period: string;
  selected: boolean;
  onPress: () => void;
}) {
  return (
    <PressableScale
      style={[styles.planCard, selected && styles.planCardSelected]}
      onPress={onPress}
      enableHaptic={false}
    >
      <Text style={styles.planTitle} numberOfLines={1}>
        {title}
      </Text>
      <View style={styles.priceRow}>
        <Text style={styles.planPrice}>{price}</Text>
        <Text style={styles.planPeriod}>{period}</Text>
      </View>
    </PressableScale>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: colors.overlay,
    justifyContent: 'flex-end',
  },
  sheet: {
    backgroundColor: colors.background,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    paddingHorizontal: spacing.xl,
    paddingTop: spacing.sm,
  },
  handle: {
    width: 40,
    height: 4,
    borderRadius: 2,
    backgroundColor: colors.sheetHandle,
    alignSelf: 'center',
    marginBottom: spacing.lg,
  },
  lockIcon: {
    alignSelf: 'center',
    marginBottom: spacing.md,
  },
  headline: {
    fontSize: 22,
    fontWeight: '700',
    color: colors.textPrimary,
    textAlign: 'center',
    marginBottom: spacing.sm,
  },
  subtitle: {
    fontSize: 14,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: spacing.xl,
    paddingHorizontal: spacing.sm,
  },
  planRow: {
    flexDirection: 'row',
    gap: spacing.md,
    marginBottom: spacing.xl,
  },
  planCard: {
    flex: 1,
    height: 100,
    borderRadius: radius.md,
    borderWidth: 2,
    borderColor: colors.border,
    backgroundColor: colors.background,
    padding: spacing.md,
    justifyContent: 'center',
  },
  planCardSelected: {
    borderColor: colors.accentGreen,
    backgroundColor: '#f0fdf4',
  },
  planTitle: {
    fontSize: 13,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.sm,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
  },
  planPrice: {
    fontSize: 22,
    fontWeight: '800',
    color: colors.primaryDark,
  },
  planPeriod: {
    fontSize: 12,
    color: colors.textTertiary,
    marginLeft: 2,
  },
  referralInput: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    fontSize: 15,
    marginBottom: spacing.md,
    ...DARK_TEXT_INPUT,
  },
  cta: {
    height: 52,
    borderRadius: 14,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.md,
  },
  ctaText: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.white,
  },
  disclaimer: {
    fontSize: 12,
    color: colors.textTertiary,
    textAlign: 'center',
    marginBottom: spacing.lg,
  },
  signInLink: {
    fontSize: 14,
    color: colors.primaryDark,
    fontWeight: '600',
    textAlign: 'center',
  },
});
