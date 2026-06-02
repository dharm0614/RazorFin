import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import Animated, { FadeInUp } from 'react-native-reanimated';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { ChevronLeft, Share2 } from 'lucide-react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { alerts } from '../api/client';
import type { AlertDetail, Receipt } from '../api/types';
import { DiffText } from '../components/DiffText';
import { MyNotesSection } from '../components/MyNotesSection';
import { InvestmentDisclaimer } from '../components/InvestmentDisclaimer';
import { ReceiptHighlight } from '../components/ui/ReceiptHighlight';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type { HomeStackParamList } from '../navigation/types';
import { hapticMedium } from '../utils/haptics';

type Props = NativeStackScreenProps<HomeStackParamList, 'AlertDetail'>;

function highlightRange(text: string, receipt: Receipt): { start: number; end: number } {
  const sentence = receipt.sentence_text?.trim();
  if (sentence) {
    const idx = text.indexOf(sentence);
    if (idx >= 0) {
      return { start: idx, end: idx + sentence.length };
    }
    const lowerIdx = text.toLowerCase().indexOf(sentence.toLowerCase());
    if (lowerIdx >= 0) {
      return { start: lowerIdx, end: lowerIdx + sentence.length };
    }
  }
  const start = Math.max(0, Math.min(receipt.sentence_char_start, text.length));
  const end = Math.max(start, Math.min(receipt.sentence_char_end, text.length));
  return { start, end };
}

function alertTypeLabel(alert: AlertDetail): { label: string; bg: string; fg: string } {
  const t = (alert.alert_type ?? '').toLowerCase();
  if (t.includes('insider')) {
    return { label: 'Insider Activity', bg: colors.receiptCurrentBg, fg: colors.accentGreen };
  }
  if (t.includes('earnings') || t.includes('transcript')) {
    return { label: 'Earnings Update', bg: 'rgba(255, 184, 0, 0.12)', fg: colors.accentAmber };
  }
  return { label: 'Material Change', bg: colors.highlight, fg: colors.accentAmber };
}

export function AlertDetailScreen({ route, navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const { alertId, ticker } = route.params;
  const [alert, setAlert] = useState<AlertDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<'diff' | 'source'>('diff');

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

  const newText = alert?.new_text ?? '';
  const activeReceipt = alert?.receipts[0];
  const highlight = useMemo(() => {
    if (!activeReceipt || !newText) return { start: 0, end: 0 };
    return highlightRange(newText, activeReceipt);
  }, [activeReceipt, newText]);

  const secUrl =
    alert?.ticker && alert.ticker.startsWith('CIK')
      ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${alert.ticker.replace('CIK', '')}`
      : `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company=${alert?.ticker ?? ''}`;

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

  const typePill = alertTypeLabel(alert);

  return (
    <View style={styles.flex}>
      <View style={[styles.navBar, { paddingTop: insets.top + spacing.sm }]}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.navBtn}>
          <ChevronLeft size={24} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.navTitle}>{alert.ticker}</Text>
        <PressableScale style={styles.navBtn} onPress={() => Linking.openURL(secUrl)}>
          <Share2 size={20} color={colors.textPrimary} />
        </PressableScale>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={{ paddingBottom: spacing['4xl'] }}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.summaryCard}>
          <View style={[styles.typeTag, { backgroundColor: typePill.bg }]}>
            <Text style={[styles.typeTagText, { color: typePill.fg }]}>{typePill.label}</Text>
          </View>
          <Text style={styles.summaryText}>{alert.summary}</Text>
        </View>

        <View style={styles.toggleRow}>
          <PressableScale
            style={[styles.toggleBtn, viewMode === 'diff' && styles.toggleActive]}
            onPress={() => setViewMode('diff')}
          >
            <Text style={[styles.toggleText, viewMode === 'diff' && styles.toggleTextActive]}>Diff View</Text>
          </PressableScale>
          <PressableScale
            style={[styles.toggleBtn, viewMode === 'source' && styles.toggleActive]}
            onPress={() => setViewMode('source')}
          >
            <Text style={[styles.toggleText, viewMode === 'source' && styles.toggleTextActive]}>Source View</Text>
          </PressableScale>
        </View>

        {viewMode === 'diff' && (alert.diff_ops?.length ?? 0) > 0 ? (
          <Animated.View entering={FadeInUp.duration(400)} style={styles.diffCard}>
            <DiffText operations={alert.diff_ops!} />
          </Animated.View>
        ) : (
          <>
            <Animated.View entering={FadeInUp.duration(400).delay(80)} style={styles.receiptPrevious}>
              <Text style={styles.receiptLabelPrev}>PREVIOUS</Text>
              <Text style={styles.receiptBody}>{alert.old_text ?? '—'}</Text>
            </Animated.View>

            <Animated.View entering={FadeInUp.duration(450).delay(160)} style={styles.receiptCurrent}>
              {newText && activeReceipt ? (
                <ReceiptHighlight
                  sentence={newText.slice(highlight.start, highlight.end) || newText.slice(0, 280)}
                  explanation={alert.summary ?? undefined}
                  disclaimer={
                    <InvestmentDisclaimer style={{ marginTop: spacing.lg }} />
                  }
                />
              ) : (
                <Text style={styles.receiptBody}>—</Text>
              )}
            </Animated.View>
          </>
        )}

        <View style={styles.btnRow}>
          <PressableScale
            style={styles.outlineBtn}
            onPress={() => Linking.openURL(secUrl)}
          >
            <Text style={styles.outlineBtnText}>View Original Filing</Text>
          </PressableScale>
          <PressableScale
            style={styles.primaryBtn}
            onPress={() => {
              void hapticMedium();
              if (
                !requireTrial(() =>
                  navigation.navigate('Chat', {
                    ticker: ticker ?? alert.ticker ?? '',
                    initialQuestion: `Explain this alert: ${alert.summary?.slice(0, 120)}`,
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
            <Text style={styles.primaryBtnText}>Ask AI About This</Text>
          </PressableScale>
        </View>

        <MyNotesSection
          ticker={alert.ticker ?? ticker ?? ''}
          alertId={alertId}
          filingId={alert.filing_id ?? undefined}
        />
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
  summaryCard: {
    backgroundColor: colors.cardBackground,
    marginHorizontal: spacing.base,
    marginTop: spacing.base,
    padding: spacing.base,
    borderRadius: radius.lg,
    ...shadows.card,
  },
  typeTag: {
    alignSelf: 'flex-start',
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radius.full,
    marginBottom: spacing.md,
  },
  typeTagText: {
    ...typography.micro,
    fontWeight: '600',
  },
  summaryText: {
    ...typography.body,
    lineHeight: 22,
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
  toggleRow: {
    flexDirection: 'row',
    marginHorizontal: spacing.base,
    marginTop: spacing.lg,
    marginBottom: spacing.md,
    gap: spacing.sm,
  },
  toggleBtn: {
    flex: 1,
    paddingVertical: spacing.sm,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
  },
  toggleActive: {
    backgroundColor: colors.accentGreen,
    borderColor: colors.accentGreen,
  },
  toggleText: { ...typography.caption, fontWeight: '600', color: colors.textSecondary },
  toggleTextActive: { color: colors.white },
  diffCard: {
    marginHorizontal: spacing.base,
    marginBottom: spacing.xl,
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  receiptPrevious: {
    marginHorizontal: spacing.base,
    marginBottom: spacing.md,
    padding: 14,
    borderRadius: radius.md,
    backgroundColor: colors.receiptPreviousBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.danger,
  },
  receiptCurrent: {
    marginHorizontal: spacing.base,
    marginBottom: spacing.xl,
    padding: 14,
    borderRadius: radius.md,
    backgroundColor: colors.receiptCurrentBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.success,
  },
  receiptLabelPrev: {
    ...typography.micro,
    fontWeight: '600',
    color: colors.danger,
    marginBottom: spacing.sm,
  },
  receiptLabelCurr: {
    ...typography.micro,
    fontWeight: '600',
    color: colors.success,
    marginBottom: spacing.sm,
  },
  receiptBody: {
    fontSize: 14,
    lineHeight: 20,
    color: colors.textPrimary,
  },
  btnRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginHorizontal: spacing.base,
  },
  outlineBtn: {
    flex: 1,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  outlineBtnText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.accentGreen,
  },
  primaryBtn: {
    flex: 1,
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
