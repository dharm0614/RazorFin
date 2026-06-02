import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { companies } from '../api/client';
import type { FilingDetail, Receipt } from '../api/types';
import { MyNotesSection } from '../components/MyNotesSection';
import { InvestmentDisclaimer } from '../components/InvestmentDisclaimer';
import { HighlightedText } from '../components/HighlightedText';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type { HomeStackParamList } from '../navigation/types';
import { formatFilingSubtext } from '../utils/filingActivity';
import { hapticMedium } from '../utils/haptics';

type Props = NativeStackScreenProps<HomeStackParamList, 'FilingDetail'>;

function highlightRange(text: string, receipt: Receipt): { start: number; end: number } {
  const sentence = receipt.sentence_text?.trim();
  if (sentence) {
    const idx = text.indexOf(sentence);
    if (idx >= 0) {
      return { start: idx, end: idx + sentence.length };
    }
  }
  const start = Math.max(0, Math.min(receipt.sentence_char_start, text.length));
  const end = Math.max(start, Math.min(receipt.sentence_char_end, text.length));
  return { start, end };
}

export function FilingDetailScreen({ route, navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const { ticker, filingId, highlight: highlightText } = route.params;
  const [filing, setFiling] = useState<FilingDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        setFiling(await companies.filingDetail(ticker, filingId, highlightText));
      } catch {
        setFiling(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [ticker, filingId, highlightText]);

  const filingText = filing?.filing_text ?? '';
  const activeReceipt = filing?.receipts[0];
  const highlightRange_ = useMemo(() => {
    if (!activeReceipt || !filingText) return { start: 0, end: 0 };
    return highlightRange(filingText, activeReceipt);
  }, [activeReceipt, filingText]);

  const secUrl = `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company=${ticker}`;

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.primaryDark} />
      </View>
    );
  }

  if (!filing) {
    return (
      <View style={styles.centered}>
        <Text style={typography.body}>Filing not found</Text>
      </View>
    );
  }

  const subtext = formatFilingSubtext(filing.filing_type, filing.filed_at);

  return (
    <View style={styles.flex}>
      <View style={[styles.navBar, { paddingTop: insets.top + spacing.sm }]}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.navBtn}>
          <Ionicons name="chevron-back" size={24} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.navTitle}>{filing.ticker}</Text>
        <PressableScale style={styles.navBtn} onPress={() => Linking.openURL(secUrl)}>
          <Ionicons name="share-outline" size={22} color={colors.textPrimary} />
        </PressableScale>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={{ paddingBottom: spacing['4xl'] }}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.summaryCard}>
          <View style={[styles.typeTag, { backgroundColor: colors.receiptCurrentBg }]}>
            <Text style={[styles.typeTagText, { color: colors.accentGreen }]}>
              No new changes detected
            </Text>
          </View>
          {subtext ? <Text style={styles.subtext}>{subtext}</Text> : null}
          <Text style={styles.summaryText}>
            Forensic comparison found no material language changes versus the previous
            filing. Review the source excerpt below.
          </Text>
        </View>

        <Text style={styles.sectionLabel}>Source Document</Text>

        <View style={styles.receiptCurrent}>
          <Text style={styles.receiptLabelCurr}>FILING EXCERPT</Text>
          {filingText ? (
            <HighlightedText
              text={filingText}
              highlightStart={highlightRange_.start}
              highlightEnd={highlightRange_.end}
              style={styles.receiptBody}
              dimSurrounding={false}
            />
          ) : (
            <Text style={styles.receiptBody}>—</Text>
          )}
        </View>

        <View style={styles.btnRow}>
          <PressableScale style={styles.outlineBtn} onPress={() => Linking.openURL(secUrl)}>
            <Text style={styles.outlineBtnText}>View Original Filing</Text>
          </PressableScale>
          <PressableScale
            style={styles.primaryBtn}
            onPress={() => {
              void hapticMedium();
              if (
                !requireTrial(() =>
                  navigation.navigate('Chat', {
                    ticker,
                    filingId,
                    filingLabel: `${filing.ticker} ${filing.filing_type ?? 'Filing'} ${subtext ?? ''}`.trim(),
                    initialQuestion: `Summarize the key points in this filing`,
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

        <MyNotesSection ticker={ticker} filingId={filingId} />

        <InvestmentDisclaimer style={styles.disclaimer} />
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.backgroundSubtle },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  navBar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.sm,
    paddingBottom: spacing.md,
    backgroundColor: colors.background,
    borderBottomWidth: 1,
    borderBottomColor: colors.borderLight,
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
    marginBottom: spacing.sm,
  },
  typeTagText: {
    ...typography.micro,
    fontWeight: '600',
  },
  subtext: {
    ...typography.caption,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  summaryText: {
    ...typography.body,
    lineHeight: 22,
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
  receiptCurrent: {
    marginHorizontal: spacing.base,
    marginBottom: spacing.xl,
    padding: 14,
    borderRadius: radius.md,
    backgroundColor: colors.receiptCurrentBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.success,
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
    color: colors.primaryDark,
  },
  primaryBtn: {
    flex: 1,
    backgroundColor: colors.primaryDark,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  primaryBtnText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.white,
  },
  disclaimer: {
    marginHorizontal: spacing.base,
    marginTop: spacing.lg,
  },
});
