import React from 'react';
import {
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, radius, spacing } from '../constants/theme';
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
              price="$50"
              period="/month"
              selected={selectedPlan === 'gold'}
              onPress={() => onSelectPlan('gold')}
            />
            <PlanCard
              title="RazorFin Platinum"
              price="$120"
              period="/month"
              selected={selectedPlan === 'platinum'}
              onPress={() => onSelectPlan('platinum')}
            />
          </View>

          <PressableScale style={styles.cta} onPress={onStartTrial}>
            <Text style={styles.ctaText}>Start Free Trial</Text>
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
