import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { companies } from '../api/client';
import type { TranscriptDetail, TranscriptTurn } from '../api/types';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import { hapticMedium } from '../utils/haptics';

type TranscriptDetailParams = {
  ticker: string;
  transcriptId: string;
  highlightSection?: string;
};

type Props = {
  route: { params: TranscriptDetailParams };
  navigation: {
    goBack: () => void;
    navigate: (screen: string, params: object) => void;
  };
};

type Tab = 'prepared' | 'qa';

function turnMatchesTab(sectionName: string | null | undefined, tab: Tab): boolean {
  const s = (sectionName || '').toLowerCase().replace(/_/g, ' ');
  if (tab === 'qa') {
    return (
      s === 'qa' ||
      s.includes('q&a') ||
      s.includes('qa section') ||
      s.includes('question')
    );
  }
  return s.includes('prepared') || s.includes('remark') || s === 'full transcript';
}

function turnsForTab(detail: TranscriptDetail, tab: Tab): TranscriptTurn[] {
  const withText = detail.turns.filter(
    (t) => turnMatchesTab(t.section_name, tab) && (t.text || '').trim().length > 0
  );
  if (withText.length > 0) return withText;

  const fallback = tab === 'prepared' ? detail.prepared_remarks : detail.qa_section;
  if (!fallback?.trim()) return [];

  const section = tab === 'prepared' ? 'prepared_remarks' : 'qa_section';
  return [
    {
      speaker_name: null,
      speaker_title: null,
      section_name: section,
      text: fallback.trim(),
    },
  ];
}

export function TranscriptDetailScreen({ route, navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { ticker, transcriptId, highlightSection } = route.params;
  const [detail, setDetail] = useState<TranscriptDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const initialTab: Tab =
    highlightSection && /qa/i.test(highlightSection) ? 'qa' : 'prepared';
  const [tab, setTab] = useState<Tab>(initialTab);

  useEffect(() => {
    (async () => {
      try {
        setDetail(await companies.transcriptDetail(ticker, transcriptId));
      } catch {
        setDetail(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [ticker, transcriptId]);

  const turns = useMemo(
    () => (detail ? turnsForTab(detail, tab) : []),
    [detail, tab]
  );

  const openChat = (excerpt: string) => {
    const trimmed = excerpt.trim().slice(0, 1500);
    if (!trimmed) return;
    void hapticMedium();
    navigation.navigate('Chat', {
      ticker,
      contextType: 'company_profile',
      initialQuestion: `Using this earnings call excerpt, what should investors take away?\n\n${trimmed}`,
    });
  };

  if (loading) {
    return (
      <View style={[styles.centered, styles.flex]}>
        <ActivityIndicator size="large" color={colors.accentGreen} />
      </View>
    );
  }

  if (!detail) {
    return (
      <View style={[styles.centered, styles.flex]}>
        <Text style={styles.errorText}>Transcript not found</Text>
      </View>
    );
  }

  const label =
    detail.fiscal_quarter && detail.fiscal_year
      ? `${detail.fiscal_quarter} ${detail.fiscal_year}`
      : detail.earnings_date
        ? new Date(detail.earnings_date).toLocaleDateString()
        : ticker;

  return (
    <View style={styles.flex}>
      <View style={[styles.navBar, { paddingTop: insets.top + spacing.xs }]}>
        <PressableScale style={styles.navBtn} onPress={() => navigation.goBack()} enableHaptic>
          <Ionicons name="chevron-back" size={24} color={colors.accentGreen} />
        </PressableScale>
        <Text style={styles.navTitle} numberOfLines={1}>
          Earnings Call
        </Text>
        <View style={styles.navBtn} />
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
      >
        <View style={styles.summaryCard}>
          <Text style={styles.companyName}>{detail.company_name ?? ticker}</Text>
          <Text style={styles.subheading}>
            {label} · {detail.call_type}
          </Text>
        </View>

        <View style={styles.tabs}>
          <PressableScale
            style={[styles.tab, tab === 'prepared' && styles.tabActive]}
            onPress={() => setTab('prepared')}
          >
            <Text style={[styles.tabText, tab === 'prepared' && styles.tabTextActive]}>
              Prepared Remarks
            </Text>
          </PressableScale>
          <PressableScale
            style={[styles.tab, tab === 'qa' && styles.tabActive]}
            onPress={() => setTab('qa')}
          >
            <Text style={[styles.tabText, tab === 'qa' && styles.tabTextActive]}>Q&A</Text>
          </PressableScale>
        </View>

        {turns.length === 0 ? (
          <Text style={styles.emptyTab}>
            No {tab === 'prepared' ? 'prepared remarks' : 'Q&A'} text for this call yet.
          </Text>
        ) : (
          turns.map((turn, i) => (
            <View key={`turn-${i}-${turn.section_name}`} style={styles.turnCard}>
              {turn.speaker_name ? (
                <Text style={styles.speaker}>{turn.speaker_name}</Text>
              ) : null}
              {turn.speaker_title ? (
                <Text style={styles.speakerTitle}>{turn.speaker_title}</Text>
              ) : null}
              <Text style={styles.turnText} selectable>
                {turn.text}
              </Text>
            </View>
          ))
        )}

        {turns.length > 0 ? (
          <PressableScale
            style={styles.askAiBtn}
            onPress={() => openChat(turns.map((t) => t.text).join('\n\n'))}
            enableHaptic
          >
            <Text style={styles.askAiBtnText}>Ask AI about this section</Text>
          </PressableScale>
        ) : null}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  centered: { justifyContent: 'center', alignItems: 'center' },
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
  scrollContent: { paddingBottom: spacing['2xl'] },
  summaryCard: {
    backgroundColor: colors.cardBackground,
    marginHorizontal: spacing.base,
    marginTop: spacing.base,
    padding: spacing.base,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  companyName: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: 4,
  },
  subheading: {
    ...typography.body,
    color: colors.textSecondary,
  },
  tabs: {
    flexDirection: 'row',
    marginHorizontal: spacing.base,
    marginTop: spacing.lg,
    marginBottom: spacing.md,
    gap: spacing.sm,
  },
  tab: {
    flex: 1,
    paddingVertical: spacing.md,
    borderRadius: radius.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.borderLight,
    alignItems: 'center',
  },
  tabActive: {
    backgroundColor: colors.primaryDark,
    borderColor: colors.primaryDark,
  },
  tabText: {
    fontWeight: '600',
    color: colors.textSecondary,
    fontSize: 14,
  },
  tabTextActive: { color: colors.white },
  turnCard: {
    marginHorizontal: spacing.base,
    marginBottom: spacing.md,
    padding: spacing.base,
    borderRadius: radius.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  speaker: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.accentGreen,
    marginBottom: 4,
  },
  speakerTitle: {
    fontSize: 13,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  turnText: {
    fontSize: 15,
    lineHeight: 24,
    color: colors.textPrimary,
  },
  emptyTab: {
    ...typography.body,
    color: colors.textSecondary,
    textAlign: 'center',
    marginHorizontal: spacing.base,
    marginTop: spacing.xl,
  },
  askAiBtn: {
    marginHorizontal: spacing.base,
    marginTop: spacing.md,
    backgroundColor: colors.primaryDark,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    alignItems: 'center',
  },
  askAiBtnText: {
    ...typography.body,
    fontWeight: '600',
    color: colors.white,
  },
  errorText: {
    ...typography.body,
    color: colors.textSecondary,
  },
});
