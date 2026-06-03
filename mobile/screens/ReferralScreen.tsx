import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Clipboard from 'expo-clipboard';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { referral } from '../api/client';
import type { ReferralStats } from '../api/types';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import { hapticMedium } from '../utils/haptics';

const HOW_IT_WORKS = [
  { icon: 'share-outline' as const, text: 'Share your code with an investor friend' },
  { icon: 'person-add-outline' as const, text: 'They sign up and get 14 days free plus one extra month' },
  { icon: 'gift-outline' as const, text: 'When they subscribe you get one free month too' },
  { icon: 'infinite-outline' as const, text: 'No limit — refer as many people as you want' },
];

export function ReferralScreen() {
  const insets = useSafeAreaInsets();
  const [stats, setStats] = useState<ReferralStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  const loadStats = useCallback(async () => {
    try {
      const data = await referral.getStats();
      setStats(data);
    } catch (error) {
      console.log('Error loading referral stats:', error);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStats();
  }, [loadStats]);

  const handleCopyCode = async () => {
    if (!stats) return;
    await Clipboard.setStringAsync(stats.code);
    void hapticMedium();
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleShare = async () => {
    if (!stats) return;
    try {
      await Share.share({
        message: `I've been using RazorFin to monitor SEC filings and get AI analysis on my portfolio. Try it free for 14 days plus an extra month on me. Use my code ${stats.code} or sign up at ${stats.referral_link}`,
        title: 'RazorFin — Portfolio Intelligence',
      });
    } catch (error) {
      console.log('Share error:', error);
    }
  };

  if (loading) {
    return (
      <View style={styles.loading}>
        <ActivityIndicator color={colors.accentGreen} />
      </View>
    );
  }

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={[
        styles.content,
        { paddingBottom: insets.bottom + spacing['2xl'] },
      ]}
    >
      <Text style={styles.title}>Refer a Friend</Text>
      <Text style={styles.subtitle}>
        Share RazorFin with fellow investors. When they subscribe after their free trial you
        both get one free month.
      </Text>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>How it works</Text>
        {HOW_IT_WORKS.map((item) => (
          <View key={item.text} style={styles.stepRow}>
            <View style={styles.stepIcon}>
              <Ionicons name={item.icon} size={18} color={colors.accentGreen} />
            </View>
            <Text style={styles.stepText}>{item.text}</Text>
          </View>
        ))}
      </View>

      <View style={[styles.card, styles.codeCard]}>
        <Text style={styles.codeLabel}>Your referral code</Text>
        <View style={styles.codeRow}>
          <Text style={styles.codeValue}>{stats?.code ?? '—'}</Text>
          <PressableScale
            onPress={handleCopyCode}
            style={[styles.copyBtn, copied && styles.copyBtnActive]}
          >
            <Ionicons
              name={copied ? 'checkmark' : 'copy-outline'}
              size={16}
              color={copied ? colors.background : colors.textPrimary}
            />
            <Text style={[styles.copyBtnText, copied && styles.copyBtnTextActive]}>
              {copied ? 'Copied' : 'Copy'}
            </Text>
          </PressableScale>
        </View>
      </View>

      <PressableScale style={styles.shareBtn} onPress={handleShare}>
        <Ionicons name="share-outline" size={20} color={colors.background} />
        <Text style={styles.shareBtnText}>Share RazorFin</Text>
      </PressableScale>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Your referrals</Text>
        <View style={styles.statsRow}>
          {[
            { label: 'Total referred', value: stats?.total_referrals ?? 0 },
            { label: 'Subscribed', value: stats?.completed_referrals ?? 0 },
            { label: 'Free months earned', value: stats?.months_credited ?? 0 },
          ].map((item) => (
            <View key={item.label} style={styles.statItem}>
              <Text style={styles.statValue}>{item.value}</Text>
              <Text style={styles.statLabel}>{item.label}</Text>
            </View>
          ))}
        </View>

        {stats && stats.months_available > 0 ? (
          <View style={styles.creditBanner}>
            <Ionicons name="gift-outline" size={18} color={colors.accentGreen} />
            <Text style={styles.creditBannerText}>
              {stats.months_available} free month
              {stats.months_available > 1 ? 's' : ''} available on your account
            </Text>
          </View>
        ) : null}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  loading: {
    flex: 1,
    backgroundColor: colors.background,
    alignItems: 'center',
    justifyContent: 'center',
  },
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    padding: spacing.xl,
  },
  title: {
    fontSize: 24,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.xs,
  },
  subtitle: {
    ...typography.body,
    color: colors.textSecondary,
    lineHeight: 22,
    marginBottom: spacing['2xl'],
  },
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.lg,
    marginBottom: spacing.lg,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  codeCard: {
    borderColor: colors.accentGreen,
  },
  cardTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  stepRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: spacing.sm,
  },
  stepIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: 'rgba(0, 210, 106, 0.12)',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: spacing.sm,
  },
  stepText: {
    flex: 1,
    fontSize: 14,
    color: colors.textSecondary,
    lineHeight: 20,
  },
  codeLabel: {
    fontSize: 13,
    color: colors.textTertiary,
    marginBottom: spacing.xs,
  },
  codeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  codeValue: {
    fontSize: 28,
    fontWeight: '700',
    letterSpacing: 2,
    color: colors.accentGreen,
    flex: 1,
  },
  copyBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: colors.borderLight,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  copyBtnActive: {
    backgroundColor: colors.accentGreen,
  },
  copyBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  copyBtnTextActive: {
    color: colors.background,
  },
  shareBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    backgroundColor: colors.accentGreen,
    borderRadius: radius.md,
    paddingVertical: spacing.base,
    marginBottom: spacing['2xl'],
  },
  shareBtnText: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.background,
  },
  statsRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  statItem: {
    alignItems: 'center',
    flex: 1,
  },
  statValue: {
    fontSize: 28,
    fontWeight: '700',
    color: colors.accentGreen,
  },
  statLabel: {
    fontSize: 12,
    color: colors.textTertiary,
    textAlign: 'center',
    marginTop: spacing.xs,
  },
  creditBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: 'rgba(0, 210, 106, 0.12)',
    borderRadius: radius.sm,
    padding: spacing.sm,
    marginTop: spacing.md,
  },
  creditBannerText: {
    flex: 1,
    fontSize: 14,
    fontWeight: '600',
    color: colors.accentGreen,
  },
});
