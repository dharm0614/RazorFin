import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';

import { companies } from '../api/client';
import type { DecisionSupportAnalysis, DecisionSupportResponse } from '../api/types';
import { formatApiError } from '../utils/apiErrors';
import { colors, radius, spacing, typography } from '../constants/theme';
import { PressableScale } from './ui/PressableScale';

interface Props {
  ticker: string;
  cachedAt?: string | null;
  initialAnalysis?: DecisionSupportAnalysis | null;
  onOpenFiling: (filingId: string, signal?: string) => void;
}

const GENERATION_STEPS = [
  'Reviewing the last 8 quarters of SEC filings…',
  'Scanning insider transactions and Form 4 activity…',
  'Comparing earnings call guidance to recent results…',
  'Synthesizing what matters for your decision…',
];

function CollapsibleSection({
  title,
  borderColor,
  open,
  onToggle,
  children,
}: {
  title: string;
  borderColor: string;
  open: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  return (
    <View style={[styles.section, { borderLeftColor: borderColor }]}>
      <TouchableOpacity onPress={onToggle} activeOpacity={0.75}>
        <Text style={styles.sectionTitle}>
          {title} {open ? '▼' : '▶'}
        </Text>
      </TouchableOpacity>
      {open ? <View style={styles.sectionBody}>{children}</View> : null}
    </View>
  );
}

function toResult(
  ticker: string,
  analysis: DecisionSupportAnalysis,
  generatedAt: string,
  cached: boolean
): DecisionSupportResponse {
  return { ticker, analysis, generated_at: generatedAt, cached };
}

export function DecisionSupportPanel({
  ticker,
  cachedAt,
  initialAnalysis,
  onOpenFiling,
}: Props) {
  const initialResult = useMemo(() => {
    if (!initialAnalysis) return null;
    const generatedAt = cachedAt ?? new Date().toISOString();
    return toResult(ticker, initialAnalysis, generatedAt, true);
  }, [ticker, cachedAt, initialAnalysis]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DecisionSupportResponse | null>(initialResult);
  const [expanded, setExpanded] = useState<string | null>(
    initialResult ? 'going_well' : null
  );
  const [stepIndex, setStepIndex] = useState(0);

  useEffect(() => {
    setResult(initialResult);
    setError(null);
    setLoading(false);
    if (initialResult) {
      setExpanded('going_well');
    }
  }, [initialResult]);

  useEffect(() => {
    if (!loading) {
      setStepIndex(0);
      return;
    }
    const id = setInterval(() => {
      setStepIndex((i) => (i + 1) % GENERATION_STEPS.length);
    }, 8000);
    return () => clearInterval(id);
  }, [loading]);

  const runAnalysis = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await companies.decisionSupport(ticker);
      setResult(data);
      setExpanded('going_well');
    } catch (err) {
      setResult(null);
      setError(
        formatApiError(
          err,
          'We could not finish the analysis right now. Please try again shortly.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  const analysis = result?.analysis;
  const generatedAt = result?.generated_at ?? cachedAt;
  const showCachedLabel = Boolean(result?.cached && generatedAt);

  const sentimentColor = (sentiment: string) => {
    if (sentiment === 'bullish') return '#3B82F6';
    if (sentiment === 'bearish') return colors.danger;
    return colors.textSecondary;
  };

  const goingWell = analysis?.going_well ?? [];
  const watchFor = analysis?.watch_for ?? [];
  const hasContent =
    analysis &&
    (goingWell.length > 0 ||
      watchFor.length > 0 ||
      Boolean(analysis.insider_activity?.summary));

  return (
    <View style={styles.wrap}>
      {!hasContent && !loading ? (
        <PressableScale style={styles.analyzeBtn} onPress={() => void runAnalysis()}>
          <Text style={styles.analyzeBtnText}>Analyze This Company</Text>
          <Text style={styles.analyzeBtnSub}>
            Deep read across filings, insiders, and earnings — typically under a minute
          </Text>
        </PressableScale>
      ) : null}

      {loading ? (
        <View style={styles.loadingBox}>
          <ActivityIndicator color={colors.accentAmber} />
          <Text style={styles.loadingTitle}>Building your analysis</Text>
          <Text style={styles.loadingText}>{GENERATION_STEPS[stepIndex]}</Text>
        </View>
      ) : null}

      {error && !loading ? (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{error}</Text>
          <PressableScale style={styles.retryBtn} onPress={() => void runAnalysis()}>
            <Text style={styles.retryText}>Try Again</Text>
          </PressableScale>
        </View>
      ) : null}

      {hasContent && analysis ? (
        <View style={styles.results}>
          {showCachedLabel && generatedAt ? (
            <Text style={styles.cachedLabel}>
              Analyzed{' '}
              {new Date(generatedAt).toLocaleDateString(undefined, {
                month: 'short',
                day: 'numeric',
                year: 'numeric',
              })}
            </Text>
          ) : null}

          <CollapsibleSection
            title="Going well"
            borderColor={colors.accentGreen}
            open={expanded === 'going_well'}
            onToggle={() =>
              setExpanded(expanded === 'going_well' ? null : 'going_well')
            }
          >
            {analysis.going_well.map((item, idx) => (
              <PressableScale
                key={`${item.source_filing_id}-${idx}`}
                style={styles.signalRow}
                onPress={() => onOpenFiling(item.source_filing_id, item.signal)}
              >
                <Text style={styles.signalText}>{item.signal}</Text>
                <Text style={styles.signalMeta}>
                  {item.filing_type} · {item.date}
                </Text>
              </PressableScale>
            ))}
          </CollapsibleSection>

          <CollapsibleSection
            title="Watch for"
            borderColor="#FFB800"
            open={expanded === 'watch_for'}
            onToggle={() =>
              setExpanded(expanded === 'watch_for' ? null : 'watch_for')
            }
          >
            {analysis.watch_for.map((item, idx) => (
              <PressableScale
                key={`${item.source_filing_id}-${idx}`}
                style={styles.signalRow}
                onPress={() => onOpenFiling(item.source_filing_id, item.signal)}
              >
                <Text style={styles.signalText}>{item.signal}</Text>
                <Text style={styles.signalMeta}>
                  {item.filing_type} · {item.date}
                </Text>
              </PressableScale>
            ))}
          </CollapsibleSection>

          <CollapsibleSection
            title="Insider activity"
            borderColor={sentimentColor(analysis.insider_activity.net_sentiment)}
            open={expanded === 'insider'}
            onToggle={() => setExpanded(expanded === 'insider' ? null : 'insider')}
          >
            <Text style={styles.insiderSummary}>
              {analysis.insider_activity.summary}
            </Text>
            {analysis.insider_activity.transactions.map((tx, idx) => (
              <View key={idx} style={styles.txRow}>
                <Text style={styles.txName}>
                  {tx.name} · {tx.role}
                </Text>
                <Text style={styles.txDetail}>
                  {tx.type} {Number(tx.shares).toLocaleString()} shares · $
                  {Number(tx.value).toLocaleString()} · {tx.date}
                </Text>
              </View>
            ))}
          </CollapsibleSection>

          <PressableScale style={styles.refreshBtn} onPress={() => void runAnalysis()}>
            <Text style={styles.refreshText}>Refresh analysis</Text>
          </PressableScale>

          <Text style={styles.disclaimer}>
            This analysis is based on publicly available SEC filings and is not
            investment advice. All claims are sourced to primary documents. Tap any
            item to verify.
          </Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginBottom: spacing.base },
  analyzeBtn: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.accentAmber,
    padding: spacing.base,
    alignItems: 'center',
  },
  analyzeBtnText: {
    color: colors.accentAmber,
    fontWeight: '700',
    fontSize: 16,
  },
  analyzeBtnSub: {
    ...typography.caption,
    textAlign: 'center',
    marginTop: spacing.xs,
    lineHeight: 18,
    color: colors.textSecondary,
  },
  loadingBox: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    alignItems: 'center',
    gap: spacing.sm,
    marginTop: spacing.sm,
  },
  loadingTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: colors.textPrimary,
    marginTop: spacing.xs,
  },
  loadingText: {
    ...typography.caption,
    textAlign: 'center',
    lineHeight: 18,
    color: colors.textSecondary,
  },
  errorBox: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginTop: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  errorText: {
    color: colors.textSecondary,
    fontSize: 14,
    lineHeight: 20,
    textAlign: 'center',
  },
  retryBtn: {
    marginTop: spacing.sm,
    alignSelf: 'center',
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  retryText: {
    color: colors.accentGreen,
    fontWeight: '600',
    fontSize: 15,
  },
  results: { marginTop: spacing.sm },
  cachedLabel: {
    fontSize: 12,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  refreshBtn: {
    alignSelf: 'center',
    paddingVertical: spacing.sm,
    marginBottom: spacing.xs,
  },
  refreshText: {
    fontSize: 13,
    fontWeight: '600',
    color: colors.accentGreen,
  },
  section: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    borderLeftWidth: 4,
    padding: spacing.base,
    marginBottom: spacing.sm,
  },
  sectionTitle: {
    fontWeight: '700',
    fontSize: 16,
    color: colors.textPrimary,
  },
  sectionBody: { marginTop: spacing.sm },
  signalRow: {
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  signalText: { fontSize: 14, color: colors.textPrimary, lineHeight: 20 },
  signalMeta: { fontSize: 12, color: colors.textSecondary, marginTop: 4 },
  insiderSummary: {
    fontSize: 14,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
    lineHeight: 20,
  },
  txRow: { marginBottom: spacing.sm },
  txName: { fontSize: 14, fontWeight: '600', color: colors.textPrimary },
  txDetail: { fontSize: 13, color: colors.textSecondary, marginTop: 2 },
  disclaimer: {
    fontSize: 11,
    color: colors.textSecondary,
    lineHeight: 16,
    marginTop: spacing.sm,
  },
});
