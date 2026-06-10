import React from 'react';
import {
  Linking,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { PRIVACY_URL, TERMS_URL } from '../config';
import { colors, radius, spacing } from '../constants/theme';
import { PressableScale } from './ui/PressableScale';
import { fontSize } from '../utils/responsive';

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
              price="$19.99"
              period="/month"
              detail="14-day free trial"
              selected={selectedPlan === 'gold'}
              onPress={() => onSelectPlan('gold')}
            />
            <PlanCard
              title="RazorFin Platinum"
              price="$49.99"
              period="/month"
              detail="14-day free trial"
              selected={selectedPlan === 'platinum'}
              onPress={() => onSelectPlan('platinum')}
            />
          </View>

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

          <PressableScale style={styles.cta} onPress={onStartTrial}>
            <Text style={styles.ctaText}>Start Free Trial</Text>
          </PressableScale>

          <Text style={styles.disclaimer}>
            Your trial starts today. Cancel anytime before day 14. Subscriptions auto-renew monthly.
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
  detail,
  selected,
  onPress,
}: {
  title: string;
  price: string;
  period: string;
  detail: string;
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
      <Text style={styles.planDetail}>{detail}</Text>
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
    fontSize: fontSize.title,
    fontWeight: '700',
    color: colors.textPrimary,
    textAlign: 'center',
    marginBottom: spacing.sm,
  },
  subtitle: {
    fontSize: fontSize.body,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
    marginBottom: spacing.xl,
    paddingHorizontal: spacing.sm,
  },
  planRow: {
    flexDirection: 'row',
    gap: spacing.md,
    marginBottom: spacing.lg,
  },
  planCard: {
    flex: 1,
    minHeight: 110,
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
    fontSize: fontSize.small,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.sm,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
  },
  planPrice: {
    fontSize: fontSize.title,
    fontWeight: '800',
    color: colors.primaryDark,
  },
  planPeriod: {
    fontSize: fontSize.small,
    color: colors.textTertiary,
    marginLeft: 2,
  },
  planDetail: {
    fontSize: fontSize.xs,
    color: colors.textSecondary,
    marginTop: spacing.xs,
  },
  legalLinks: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 20,
    marginBottom: spacing.md,
    paddingHorizontal: spacing.lg,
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
  cta: {
    height: 52,
    borderRadius: 14,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.md,
  },
  ctaText: {
    fontSize: fontSize.medium,
    fontWeight: '700',
    color: colors.white,
  },
  disclaimer: {
    fontSize: fontSize.small,
    color: colors.textTertiary,
    textAlign: 'center',
    marginBottom: spacing.lg,
  },
  signInLink: {
    fontSize: fontSize.body,
    color: colors.primaryDark,
    fontWeight: '600',
    textAlign: 'center',
  },
});
