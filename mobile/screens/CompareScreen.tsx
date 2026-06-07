import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { companies, portfolio, watchlist } from '../api/client';
import type { CompanyComparisonEntry, CompanyComparisonResponse } from '../api/types';
import { PressableScale } from '../components/ui/PressableScale';
import { useTrial } from '../context/TrialContext';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { ChatScreenParams } from '../navigation/chatParams';
import type { RootStackParamList } from '../navigation/types';
import { hapticMedium } from '../utils/haptics';

type Props = NativeStackScreenProps<RootStackParamList, 'Compare'>;

type MetricRow = {
  label: string;
  values: (string | number | null | undefined)[];
  higherIsBetter?: boolean;
  lowerIsBetter?: boolean;
};

const SUGGESTED_QUESTIONS = [
  'How do these companies compare on profitability?',
  'Which has the strongest insider buying?',
  'Which looks most attractive based on valuation?',
  'Which has the most concerning recent filing language?',
];

function formatMoney(n: number | null | undefined): string {
  if (n == null) return '—';
  if (Math.abs(n) >= 1e12) return `$${(n / 1e12).toFixed(2)}T`;
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  return `$${n.toLocaleString()}`;
}

function formatPct(n: number | null | undefined): string {
  if (n == null) return '—';
  const val = Math.abs(n) <= 1 ? n * 100 : n;
  return `${val.toFixed(1)}%`;
}

function buildRows(
  tickers: string[],
  data: Record<string, CompanyComparisonEntry>
): MetricRow[] {
  const get = (t: string) => data[t];
  return [
    {
      label: 'Current price',
      values: tickers.map((t) => {
        const p = get(t)?.current_price;
        return p != null ? `$${p.toFixed(2)}` : '—';
      }),
    },
    {
      label: 'Price change',
      values: tickers.map((t) => formatPct(get(t)?.price_change)),
      higherIsBetter: true,
    },
    {
      label: 'Market cap',
      values: tickers.map((t) => formatMoney(get(t)?.market_cap)),
    },
    {
      label: 'Revenue growth YoY',
      values: tickers.map((t) => formatPct(get(t)?.financials?.revenue_growth_yoy)),
      higherIsBetter: true,
    },
    {
      label: 'Gross margin',
      values: tickers.map((t) => formatPct(get(t)?.financials?.gross_margin)),
      higherIsBetter: true,
    },
    {
      label: 'Operating margin',
      values: tickers.map((t) => formatPct(get(t)?.financials?.operating_margin)),
      higherIsBetter: true,
    },
    {
      label: 'P/E ratio',
      values: tickers.map((t) => {
        const v = get(t)?.valuation?.pe_ratio;
        return v != null ? v.toFixed(1) : '—';
      }),
      lowerIsBetter: true,
    },
    {
      label: 'ROE',
      values: tickers.map((t) => formatPct(get(t)?.valuation?.roe)),
      higherIsBetter: true,
    },
    {
      label: 'ROIC',
      values: tickers.map((t) => formatPct(get(t)?.valuation?.roic)),
      higherIsBetter: true,
    },
    {
      label: 'Debt to equity',
      values: tickers.map((t) => {
        const v = get(t)?.valuation?.debt_to_equity;
        return v != null ? v.toFixed(2) : '—';
      }),
      lowerIsBetter: true,
    },
    {
      label: 'Insider sentiment (90d)',
      values: tickers.map((t) => get(t)?.insider_activity?.sentiment ?? '—'),
    },
    {
      label: 'Earnings surprise avg',
      values: tickers.map((t) => formatPct(get(t)?.earnings?.avg_surprise_percent)),
      higherIsBetter: true,
    },
    {
      label: 'Last filing date',
      values: tickers.map((t) => {
        const d = get(t)?.filing?.last_filing_date;
        return d ? new Date(d).toLocaleDateString() : '—';
      }),
    },
    {
      label: 'Material changes',
      values: tickers.map((t) =>
        get(t)?.filing?.has_material_changes ? 'Yes' : 'No'
      ),
      lowerIsBetter: true,
    },
  ];
}

function parseNumeric(val: string | number | null | undefined): number | null {
  if (val == null || val === '—') return null;
  if (typeof val === 'number') return val;
  if (val === 'Yes') return 1;
  if (val === 'No') return 0;
  if (val === 'bullish') return 3;
  if (val === 'neutral') return 2;
  if (val === 'bearish') return 1;
  const cleaned = val.replace(/[$,%]/g, '');
  const n = parseFloat(cleaned);
  return Number.isNaN(n) ? null : n;
}

function cellHighlight(
  row: MetricRow,
  idx: number,
  values: (string | number | null | undefined)[]
): 'best' | 'worst' | null {
  if (!row.higherIsBetter && !row.lowerIsBetter) return null;
  const nums = values.map(parseNumeric);
  const valid = nums.filter((n) => n != null) as number[];
  if (valid.length < 2) return null;
  const best = row.lowerIsBetter ? Math.min(...valid) : Math.max(...valid);
  const worst = row.lowerIsBetter ? Math.max(...valid) : Math.min(...valid);
  if (best === worst) return null;
  const v = nums[idx];
  if (v == null) return null;
  if (v === best) return 'best';
  if (v === worst) return 'worst';
  return null;
}

export function CompareScreen({ navigation, route }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const initial = route.params?.initialTickers ?? [];
  const [slots, setSlots] = useState<(string | null)[]>([
    initial[0]?.toUpperCase() ?? null,
    initial[1]?.toUpperCase() ?? null,
    initial[2]?.toUpperCase() ?? null,
  ]);
  const [queries, setQueries] = useState(['', '', '']);
  const [suggestions, setSuggestions] = useState<Record<number, { ticker: string; name: string | null }[]>>({});
  const [priorityTickers, setPriorityTickers] = useState<string[]>([]);
  const [comparison, setComparison] = useState<CompanyComparisonResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [aiQuestion, setAiQuestion] = useState('');

  const activeTickers = useMemo(
    () => slots.filter((s): s is string => Boolean(s)),
    [slots]
  );

  const loadComparison = useCallback(async () => {
    if (activeTickers.length < 2) {
      setComparison(null);
      return;
    }
    setLoading(true);
    try {
      setComparison(await companies.compare(activeTickers));
    } catch {
      setComparison(null);
    } finally {
      setLoading(false);
    }
  }, [activeTickers]);

  useEffect(() => {
    void loadComparison();
  }, [loadComparison]);

  useEffect(() => {
    void (async () => {
      try {
        const [holdings, watch] = await Promise.all([
          portfolio.holdings(),
          watchlist.list(),
        ]);
        const tickers = [
          ...holdings.map((h) => h.ticker.toUpperCase()),
          ...watch.map((w) => w.ticker.toUpperCase()),
        ];
        setPriorityTickers([...new Set(tickers)]);
      } catch {
        setPriorityTickers([]);
      }
    })();
  }, []);

  const searchSlot = async (index: number, q: string) => {
    setQueries((prev) => {
      const next = [...prev];
      next[index] = q;
      return next;
    });
    const trimmed = q.trim();
    if (!trimmed) {
      setSuggestions((prev) => ({ ...prev, [index]: [] }));
      return;
    }
    try {
      const results = await companies.search(trimmed);
      const prioritized = [
        ...results.filter((r) => priorityTickers.includes(r.ticker.toUpperCase())),
        ...results.filter((r) => !priorityTickers.includes(r.ticker.toUpperCase())),
      ].slice(0, 8);
      setSuggestions((prev) => ({
        ...prev,
        [index]: prioritized.map((r) => ({
          ticker: r.ticker,
          name: r.company_name,
        })),
      }));
    } catch {
      setSuggestions((prev) => ({ ...prev, [index]: [] }));
    }
  };

  const selectTicker = (index: number, ticker: string) => {
    setSlots((prev) => {
      const next = [...prev];
      next[index] = ticker.toUpperCase();
      return next;
    });
    setQueries((prev) => {
      const next = [...prev];
      next[index] = ticker.toUpperCase();
      return next;
    });
    setSuggestions((prev) => ({ ...prev, [index]: [] }));
  };

  const buildCompareQuestion = useCallback(
    (question: string) => `Comparing ${activeTickers.join(', ')}: ${question.trim()}`,
    [activeTickers]
  );

  const openCompareChat = useCallback(
    (question?: string) => {
      if (activeTickers.length < 2) return;
      void hapticMedium();

      const trimmed = question?.trim();
      const chatParams: ChatScreenParams = {
        ticker: activeTickers[0],
        filingLabel: `Compare ${activeTickers.join(' · ')}`,
        contextType: 'general',
        contextData: comparison
          ? (JSON.parse(
              JSON.stringify({
                compare_tickers: activeTickers,
                comparison: comparison.comparison,
              })
            ) as Record<string, unknown>)
          : { compare_tickers: activeTickers },
        presentationModal: true,
        ...(trimmed
          ? {
              initialQuestion: buildCompareQuestion(trimmed),
              autoSend: true,
            }
          : { autoFocus: true }),
      };

      if (
        !requireTrial(() => {
          navigation.navigate('ContextChat', chatParams);
        })
      ) {
        return;
      }
    },
    [activeTickers, buildCompareQuestion, comparison, navigation, requireTrial]
  );

  const rows = comparison ? buildRows(activeTickers, comparison.comparison) : [];

  return (
    <View style={[styles.flex, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.backBtn}>
          <Ionicons name="arrow-back" size={22} color={colors.textPrimary} />
        </PressableScale>
        <Text style={styles.title}>Compare Companies</Text>
        <View style={styles.backBtn} />
      </View>

      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <Text style={styles.sectionLabel}>SELECT COMPANIES (2–3)</Text>
        {[0, 1, 2].map((index) => (
          <View key={index} style={styles.slotWrap}>
            <TextInput
              style={styles.input}
              placeholder={`Company ${index + 1}${index < 2 ? ' (required)' : ' (optional)'}`}
              placeholderTextColor={colors.textTertiary}
              value={queries[index]}
              onChangeText={(text) => void searchSlot(index, text)}
              autoCapitalize="characters"
            />
            {(suggestions[index] ?? []).length > 0 ? (
              <View style={styles.suggestBox}>
                {(suggestions[index] ?? []).map((s) => (
                  <TouchableOpacity
                    key={s.ticker}
                    onPress={() => selectTicker(index, s.ticker)}
                    style={styles.suggestRow}
                  >
                    <Text style={styles.suggestTicker}>{s.ticker}</Text>
                    <Text style={styles.suggestName} numberOfLines={1}>
                      {s.name ?? '—'}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            ) : null}
          </View>
        ))}

        {loading ? (
          <ActivityIndicator color={colors.accentGreen} style={{ marginVertical: spacing.lg }} />
        ) : null}

        {comparison && activeTickers.length >= 2 ? (
          <>
            <Text style={styles.sectionLabel}>SIDE BY SIDE</Text>
            <View style={styles.table}>
              <View style={styles.tableHeader}>
                <Text style={[styles.cellLabel, styles.metricCol]}>Metric</Text>
                {activeTickers.map((t) => (
                  <Text key={t} style={styles.cellHeader}>
                    {t}
                  </Text>
                ))}
              </View>
              {rows.map((row) => (
                <View key={row.label} style={styles.tableRow}>
                  <Text style={[styles.cellLabel, styles.metricCol]}>{row.label}</Text>
                  {row.values.map((val, idx) => {
                    const hl = cellHighlight(row, idx, row.values);
                    return (
                      <Text
                        key={`${row.label}-${idx}`}
                        style={[
                          styles.cellValue,
                          hl === 'best' && styles.cellBest,
                          hl === 'worst' && styles.cellWorst,
                        ]}
                      >
                        {val ?? '—'}
                      </Text>
                    );
                  })}
                </View>
              ))}
            </View>
          </>
        ) : null}

        <Text style={styles.sectionLabel}>ASK AI</Text>
        <View style={styles.aiBox}>
          {SUGGESTED_QUESTIONS.map((q) => (
            <TouchableOpacity key={q} style={styles.suggestChip} onPress={() => openCompareChat(q)}>
              <Text style={styles.suggestChipText}>{q}</Text>
            </TouchableOpacity>
          ))}
          <TextInput
            style={styles.aiInput}
            placeholder="Ask anything about these companies..."
            placeholderTextColor={colors.textTertiary}
            value={aiQuestion}
            onChangeText={setAiQuestion}
            multiline
          />
          <TouchableOpacity
            style={[styles.aiBtn, activeTickers.length < 2 && styles.aiBtnDisabled]}
            disabled={activeTickers.length < 2}
            onPress={() => openCompareChat(aiQuestion || undefined)}
          >
            <Text style={styles.aiBtnText}>Ask AI</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </View>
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
    borderBottomColor: colors.border,
  },
  backBtn: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  title: { flex: 1, textAlign: 'center', fontSize: 17, fontWeight: '700', color: colors.textPrimary },
  scroll: { padding: spacing.base, paddingBottom: spacing['4xl'] },
  sectionLabel: {
    ...typography.micro,
    color: colors.textTertiary,
    letterSpacing: 1,
    marginBottom: spacing.md,
    marginTop: spacing.lg,
  },
  slotWrap: { marginBottom: spacing.md },
  input: {
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: spacing.md,
    paddingVertical: 14,
    color: colors.textPrimary,
    fontSize: 15,
  },
  suggestBox: {
    marginTop: 4,
    backgroundColor: colors.cardBackground,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: 'hidden',
  },
  suggestRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.sm,
  },
  suggestTicker: { fontWeight: '700', color: colors.accentGreen, width: 56 },
  suggestName: { flex: 1, color: colors.textSecondary, fontSize: 14 },
  table: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: 'hidden',
  },
  tableHeader: { flexDirection: 'row', backgroundColor: colors.cardGradientEnd, paddingVertical: 10 },
  tableRow: {
    flexDirection: 'row',
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingVertical: 10,
  },
  metricCol: { flex: 1.4 },
  cellLabel: { flex: 1, paddingHorizontal: 8, fontSize: 12, color: colors.textSecondary },
  cellHeader: {
    flex: 1,
    paddingHorizontal: 6,
    fontSize: 12,
    fontWeight: '700',
    color: colors.accentGreen,
    textAlign: 'center',
  },
  cellValue: {
    flex: 1,
    paddingHorizontal: 6,
    fontSize: 12,
    color: colors.textPrimary,
    textAlign: 'center',
  },
  cellBest: { color: colors.accentGreen, fontWeight: '700' },
  cellWorst: { color: colors.danger, fontWeight: '700' },
  aiBox: { gap: spacing.sm },
  suggestChip: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.full,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: colors.border,
  },
  suggestChipText: { color: colors.textSecondary, fontSize: 13 },
  aiInput: {
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    color: colors.textPrimary,
    minHeight: 80,
    textAlignVertical: 'top',
  },
  aiBtn: {
    backgroundColor: colors.accentGreen,
    borderRadius: radius.md,
    paddingVertical: 14,
    alignItems: 'center',
  },
  aiBtnDisabled: { opacity: 0.5 },
  aiBtnText: { color: colors.background, fontWeight: '700', fontSize: 16 },
});
