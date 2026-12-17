import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { filings } from '../api/client';
import type { FilingContent, FilingContentChunk } from '../api/types';
import { HighlightedText } from '../components/HighlightedText';
import { MyNotesSection } from '../components/MyNotesSection';
import { InvestmentDisclaimer } from '../components/InvestmentDisclaimer';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import type {
  WatchlistStackParamList,
  ChatStackParamList,
  HomeStackParamList,
  SearchStackParamList,
} from '../navigation/types';
import { formatFilingSubtext } from '../utils/filingActivity';
import { hapticMedium } from '../utils/haptics';
import { chunkHighlightRange, type ChunkHighlightRange } from '../utils/chunkHighlightRange';

type Props =
  | NativeStackScreenProps<HomeStackParamList, 'FilingDetail'>
  | NativeStackScreenProps<WatchlistStackParamList, 'FilingDetail'>
  | NativeStackScreenProps<SearchStackParamList, 'FilingDetail'>
  | NativeStackScreenProps<ChatStackParamList, 'FilingDetail'>;

function normalizeSection(value: string): string {
  return value.toLowerCase().replace(/_/g, ' ').trim();
}

function sentenceRangeForChunk(
  chunk: FilingContentChunk,
  sentenceCharStart?: number,
  sentenceCharEnd?: number
): ChunkHighlightRange | null {
  if (typeof sentenceCharStart !== 'number' || typeof sentenceCharEnd !== 'number') return null;
  if (typeof chunk.char_start !== 'number') return null;
  return chunkHighlightRange({
    textLength: chunk.text.length,
    chunkCharStart: chunk.char_start,
    chunkCharEnd: chunk.char_end,
    sentenceCharStart,
    sentenceCharEnd,
  });
}

function sectionMatches(chunk: FilingContentChunk, highlight?: string | null): boolean {
  if (!highlight?.trim()) return false;
  const needle = normalizeSection(highlight);
  const section = normalizeSection(chunk.section || '');
  if (needle && section.includes(needle.slice(0, 30))) return true;
  if (needle && normalizeSection(chunk.text).includes(needle.slice(0, 40))) return true;
  return false;
}

export function FilingDetailScreen({ route, navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const { filingId, highlight: highlightText, sentenceCharStart, sentenceCharEnd } = route.params;
  const routeTicker = route.params.ticker;

  const [filing, setFiling] = useState<FilingContent | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<ScrollView>(null);
  const sectionOffsets = useRef<Record<number, number>>({});

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        setLoading(true);
        setError(null);
        const content = await filings.getContent(filingId, highlightText);
        if (!cancelled) setFiling(content);
      } catch {
        if (!cancelled) {
          setFiling(null);
          setError(
            'This filing document could not be loaded. The source data may not be available for this specific citation.'
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [filingId, highlightText]);

  const highlightSection = filing?.highlight_section ?? highlightText ?? null;

  const chunks = useMemo((): FilingContentChunk[] => {
    if (!filing) return [];
    if (filing.chunks?.length) return filing.chunks;
    if (filing.filing_text) {
      return [{ text: filing.filing_text, section: 'Document', index: 0 }];
    }
    return [];
  }, [filing]);

  const highlightedIndex = useMemo(() => {
    if (!chunks.length) return -1;
    const sentenceIdx = chunks.findIndex(
      (chunk) => sentenceRangeForChunk(chunk, sentenceCharStart, sentenceCharEnd) != null
    );
    if (sentenceIdx >= 0) return sentenceIdx;
    if (highlightSection) {
      const idx = chunks.findIndex((c) => sectionMatches(c, highlightSection));
      if (idx >= 0) return idx;
    }
    if (highlightText) {
      const idx = chunks.findIndex((c) => sectionMatches(c, highlightText));
      if (idx >= 0) return idx;
    }
    return -1;
  }, [chunks, sentenceCharStart, sentenceCharEnd, highlightSection, highlightText]);

  useEffect(() => {
    if (highlightedIndex < 0 || loading) return;
    const y = sectionOffsets.current[highlightedIndex];
    if (y == null) return;
    const t = setTimeout(() => {
      scrollRef.current?.scrollTo({ y: Math.max(0, y - 24), animated: true });
    }, 350);
    return () => clearTimeout(t);
  }, [highlightedIndex, loading, filing]);

  const displayTicker = filing?.ticker ?? routeTicker ?? '';
  const subtext = formatFilingSubtext(filing?.filing_type ?? null, filing?.filed_at ?? null);
  const headerTitle = filing?.company_name ?? displayTicker;

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.primaryDark} />
      </View>
    );
  }

  if (error || !filing) {
    return (
      <View style={styles.flex}>
        <View style={[styles.navBar, { paddingTop: insets.top + spacing.sm }]}>
          <PressableScale onPress={() => navigation.goBack()} style={styles.navBtn}>
            <Ionicons name="chevron-back" size={24} color={colors.textPrimary} />
          </PressableScale>
          <Text style={styles.navTitle}>Source document</Text>
          <View style={styles.navBtn} />
        </View>
        <View style={styles.errorWrap}>
          <Ionicons name="document-outline" size={48} color={colors.textTertiary} />
          <Text style={styles.errorTitle}>Filing content unavailable</Text>
          <Text style={styles.errorBody}>
            {error ??
              'This filing document could not be loaded. The source data may not be available for this specific citation.'}
          </Text>
        </View>
      </View>
    );
  }

  return (
    <View style={styles.flex}>
      <View style={[styles.navBar, { paddingTop: insets.top + spacing.sm }]}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.navBtn}>
          <Ionicons name="chevron-back" size={24} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.navTitle} numberOfLines={1}>
          {headerTitle}
        </Text>
        <View style={styles.navBtn} />
      </View>

      <ScrollView
        ref={scrollRef}
        style={styles.scroll}
        contentContainerStyle={{ paddingBottom: spacing['4xl'] }}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.summaryCard}>
          <Text style={styles.companyName}>{filing.company_name ?? displayTicker}</Text>
          <Text style={styles.tickerLine}>
            {displayTicker}
            {filing.filing_type ? ` · ${filing.filing_type}` : ''}
          </Text>
          {subtext ? <Text style={styles.subtext}>{subtext}</Text> : null}
          {highlightSection ? (
            <View style={styles.highlightTag}>
              <Text style={styles.highlightTagText}>
                Cited section: {highlightSection.replace(/_/g, ' ')}
              </Text>
            </View>
          ) : null}
        </View>

        <Text style={styles.sectionLabel}>Source document</Text>

        {chunks.length === 0 ? (
          <View style={styles.emptyChunk}>
            <Text style={styles.emptyChunkText}>No document text is available for this filing.</Text>
          </View>
        ) : (
          chunks.map((chunk, index) => {
            const isHighlighted = index === highlightedIndex;
            const sectionLabel = (chunk.section || 'General').replace(/_/g, ' ');
            const sentenceRange = sentenceRangeForChunk(
              chunk,
              sentenceCharStart,
              sentenceCharEnd
            );
            return (
              <View
                key={`${chunk.index}-${index}`}
                onLayout={(e) => {
                  sectionOffsets.current[index] = e.nativeEvent.layout.y;
                }}
                style={[
                  styles.chunkCard,
                  isHighlighted && styles.chunkCardHighlighted,
                ]}
              >
                <Text style={styles.chunkSection}>{sectionLabel}</Text>
                {sentenceRange ? (
                  <HighlightedText
                    text={chunk.text}
                    highlightStart={sentenceRange.start}
                    highlightEnd={sentenceRange.end}
                    style={styles.chunkBody}
                  />
                ) : (
                  <Text style={styles.chunkBody}>{chunk.text}</Text>
                )}
              </View>
            );
          })
        )}

        {displayTicker ? (
          <View style={styles.btnRow}>
            <PressableScale
              style={styles.primaryBtn}
              onPress={() => {
                void hapticMedium();
                if (
                  !requireTrial(() =>
                    navigation.navigate('Chat', {
                      ticker: displayTicker,
                      filingId,
                      filingLabel: `${displayTicker} ${filing.filing_type ?? 'Filing'} ${subtext ?? ''}`.trim(),
                      initialQuestion: 'Summarize the key points in this filing',
                    })
                  )
                ) {
                  return;
                }
              }}
              enableHaptic={false}
            >
              <Text style={styles.primaryBtnText}>Ask AI about this</Text>
            </PressableScale>
          </View>
        ) : null}

        {displayTicker ? (
          <MyNotesSection ticker={displayTicker} filingId={filingId} />
        ) : null}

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
  companyName: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: 4,
  },
  tickerLine: {
    ...typography.body,
    color: colors.textSecondary,
    marginBottom: spacing.xs,
  },
  subtext: {
    ...typography.caption,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  highlightTag: {
    alignSelf: 'flex-start',
    backgroundColor: colors.receiptCurrentBg,
    borderRadius: radius.full,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    marginTop: spacing.xs,
  },
  highlightTagText: {
    ...typography.micro,
    fontWeight: '600',
    color: colors.success,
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
  chunkCard: {
    marginHorizontal: spacing.base,
    marginBottom: spacing.md,
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  chunkCardHighlighted: {
    borderLeftWidth: 3,
    borderLeftColor: colors.accentGreen,
    backgroundColor: colors.receiptCurrentBg,
  },
  chunkSection: {
    ...typography.micro,
    fontWeight: '600',
    color: colors.textTertiary,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginBottom: spacing.sm,
  },
  chunkBody: {
    fontSize: 14,
    lineHeight: 22,
    color: colors.textPrimary,
  },
  emptyChunk: {
    marginHorizontal: spacing.base,
    padding: spacing.base,
  },
  emptyChunkText: {
    ...typography.body,
    color: colors.textSecondary,
  },
  btnRow: {
    marginHorizontal: spacing.base,
    marginTop: spacing.md,
  },
  primaryBtn: {
    width: '100%',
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
  errorWrap: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 32,
  },
  errorTitle: {
    color: colors.textPrimary,
    fontSize: 17,
    fontWeight: '600',
    textAlign: 'center',
    marginTop: 16,
    marginBottom: 8,
  },
  errorBody: {
    color: colors.textSecondary,
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
  },
});
