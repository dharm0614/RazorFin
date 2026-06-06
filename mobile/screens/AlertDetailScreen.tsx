import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import Animated, { FadeInUp } from 'react-native-reanimated';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { ChevronLeft } from 'lucide-react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { alerts } from '../api/client';
import type { AlertDetail } from '../api/types';
import { DiffText } from '../components/DiffText';
import { MyNotesSection } from '../components/MyNotesSection';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type { HomeStackParamList } from '../navigation/types';
import { hapticMedium } from '../utils/haptics';

type Props = NativeStackScreenProps<HomeStackParamList, 'AlertDetail'>;

function formatFiledDate(iso: string | null | undefined): string {
  if (!iso) return 'Date unknown';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'Date unknown';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

export function AlertDetailScreen({ route, navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const { alertId, ticker } = route.params;
  const [alert, setAlert] = useState<AlertDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const data = await alerts.detail(alertId);
        setAlert(data);
        await alerts.markOpen(alertId);
      } catch {
        setAlert(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [alertId]);

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.primaryDark} />
      </View>
    );
  }

  if (!alert) {
    return (
      <View style={styles.centered}>
        <Text style={typography.body}>Alert not found</Text>
      </View>
    );
  }

  const contextReceipt = alert.receipts[0];
  const hasDiff = (alert.diff_ops?.length ?? 0) > 0;

  return (
    <View style={styles.flex}>
      <View style={[styles.navBar, { paddingTop: insets.top + spacing.sm }]}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.navBtn}>
          <ChevronLeft size={24} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.navTitle}>{alert.ticker}</Text>
        <View style={styles.navBtn} />
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={{ paddingBottom: spacing['4xl'] }}
        showsVerticalScrollIndicator={false}
      >
        {/* 1. Filing banner */}
        <Animated.View entering={FadeInUp.duration(350)} style={styles.banner}>
          <Text style={styles.bannerType}>{alert.filing_type ?? 'SEC Filing'}</Text>
          <Text style={styles.bannerCompany}>
            {alert.company_name ?? alert.ticker ?? ticker ?? 'Company'}
          </Text>
          <Text style={styles.bannerMeta}>
            Filed {formatFiledDate(alert.filed_at)}
            {alert.section_name ? ` · ${alert.section_name}` : ''}
          </Text>
        </Animated.View>

        {/* 2. AI summary */}
        <Text style={styles.sectionLabel}>Why this matters</Text>
        <Animated.View entering={FadeInUp.duration(400).delay(60)} style={styles.summaryCard}>
          <Text style={styles.summaryText}>
            {alert.summary ?? alert.change_summary ?? 'A material change was detected in this filing.'}
          </Text>
        </Animated.View>

        {/* 3. Visual diff */}
        <Text style={styles.sectionLabel}>What changed</Text>
        {hasDiff ? (
          <Animated.View entering={FadeInUp.duration(400).delay(120)} style={styles.diffCard}>
            <DiffText operations={alert.diff_ops!} />
          </Animated.View>
        ) : (
          <Animated.View entering={FadeInUp.duration(400).delay(120)} style={styles.fallbackDiff}>
            {alert.old_text ? (
              <View style={styles.removedBlock}>
                <Text style={styles.removedLabel}>REMOVED</Text>
                <Text style={styles.removedText}>{alert.old_text}</Text>
              </View>
            ) : null}
            {alert.new_text ? (
              <View style={styles.addedBlock}>
                <Text style={styles.addedLabel}>ADDED</Text>
                <Text style={styles.addedText}>{alert.new_text}</Text>
              </View>
            ) : null}
          </Animated.View>
        )}

        {/* 4. Context */}
        {contextReceipt ? (
          <>
            <Text style={styles.sectionLabel}>Context in filing</Text>
            <Animated.View entering={FadeInUp.duration(400).delay(180)} style={styles.contextCard}>
              <Text style={styles.contextMeta}>
                {contextReceipt.section_name}
                {contextReceipt.page_number ? ` · Page ${contextReceipt.page_number}` : ''}
              </Text>
              <Text style={styles.contextBody}>{contextReceipt.chunk_raw_text}</Text>
            </Animated.View>
          </>
        ) : null}

        {/* 5. My Notes */}
        <Text style={styles.sectionLabel}>My notes</Text>
        <MyNotesSection
          ticker={alert.ticker ?? ticker ?? ''}
          alertId={alertId}
          filingId={alert.filing_id ?? undefined}
        />

        {/* 6. Ask AI */}
        <View style={styles.btnRow}>
          <PressableScale
            style={styles.primaryBtn}
            onPress={() => {
              void hapticMedium();
              if (
                !requireTrial(() =>
                  navigation.navigate('Chat', {
                    ticker: ticker ?? alert.ticker ?? '',
                    initialQuestion: `Explain this filing change and why it matters: ${(alert.change_summary ?? alert.summary ?? '').slice(0, 160)}`,
                    contextType: 'alert_detail',
                    contextData: JSON.parse(JSON.stringify(alert)) as Record<string, unknown>,
                    filingLabel: `${alert.ticker ?? ticker} Alert`,
                  })
                )
              ) {
                return;
              }
            }}
            enableHaptic={false}
          >
            <Text style={styles.primaryBtnText}>Ask AI About This Change</Text>
          </PressableScale>
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: colors.background },
  navBar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.sm,
    paddingBottom: spacing.md,
    backgroundColor: colors.background,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  navBtn: {
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  navTitle: {
    flex: 1,
    textAlign: 'center',
    fontSize: 17,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  scroll: { flex: 1 },
  banner: {
    marginHorizontal: spacing.base,
    marginTop: spacing.base,
    padding: spacing.lg,
    borderRadius: radius.lg,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    ...shadows.card,
  },
  bannerType: {
    ...typography.micro,
    fontWeight: '700',
    color: colors.accentAmber,
    textTransform: 'uppercase',
    letterSpacing: 1,
    marginBottom: spacing.xs,
  },
  bannerCompany: {
    fontSize: 22,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: 4,
  },
  bannerMeta: {
    ...typography.caption,
    color: colors.textSecondary,
  },
  sectionLabel: {
    ...typography.micro,
    fontSize: 11,
    fontWeight: '600',
    color: colors.textTertiary,
    textTransform: 'uppercase',
    letterSpacing: 1,
    marginHorizontal: spacing.base,
    marginTop: spacing.xl,
    marginBottom: spacing.md,
  },
  summaryCard: {
    backgroundColor: colors.cardBackground,
    marginHorizontal: spacing.base,
    padding: spacing.base,
    borderRadius: radius.lg,
    borderLeftWidth: 3,
    borderLeftColor: colors.accentGreen,
    ...shadows.card,
  },
  summaryText: {
    ...typography.body,
    lineHeight: 24,
    color: colors.textPrimary,
  },
  diffCard: {
    marginHorizontal: spacing.base,
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  fallbackDiff: {
    marginHorizontal: spacing.base,
    gap: spacing.md,
  },
  removedBlock: {
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.receiptPreviousBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.danger,
  },
  removedLabel: {
    ...typography.micro,
    fontWeight: '700',
    color: colors.danger,
    marginBottom: spacing.sm,
  },
  removedText: {
    fontSize: 14,
    lineHeight: 22,
    color: colors.textPrimary,
    textDecorationLine: 'line-through',
  },
  addedBlock: {
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.receiptCurrentBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.accentGreen,
  },
  addedLabel: {
    ...typography.micro,
    fontWeight: '700',
    color: colors.accentGreen,
    marginBottom: spacing.sm,
  },
  addedText: {
    fontSize: 14,
    lineHeight: 22,
    color: colors.textPrimary,
  },
  contextCard: {
    marginHorizontal: spacing.base,
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
  },
  contextMeta: {
    ...typography.micro,
    fontWeight: '600',
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  contextBody: {
    fontSize: 14,
    lineHeight: 22,
    color: colors.textSecondary,
  },
  btnRow: {
    marginHorizontal: spacing.base,
    marginTop: spacing.xl,
  },
  primaryBtn: {
    width: '100%',
    backgroundColor: colors.accentGreen,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  primaryBtnText: {
    ...typography.body,
    fontWeight: '700',
    color: colors.background,
  },
});
