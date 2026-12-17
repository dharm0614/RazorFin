import React, { useCallback, useEffect, useLayoutEffect, useState } from 'react';
import {
  ActivityIndicator,
  LayoutAnimation,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  UIManager,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Bot, ChevronDown, ChevronLeft } from 'lucide-react-native';

import { companies } from '../api/client';
import type { EarningsBrief, EarningsBriefSection, Receipt } from '../api/types';
import { formatApiError } from '../utils/apiErrors';
import { chunkHighlightRange } from '../utils/chunkHighlightRange';
import { InvestmentDisclaimer } from '../components/InvestmentDisclaimer';
import { HighlightedText } from '../components/HighlightedText';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useTrial } from '../context/TrialContext';
import { navigationRef } from '../navigation/navigationRef';
import type { ChatScreenParams } from '../navigation/chatParams';
import type { HomeStackParamList, RootStackParamList } from '../navigation/types';

type Props =
  | NativeStackScreenProps<HomeStackParamList, 'EarningsBrief'>
  | NativeStackScreenProps<RootStackParamList, 'EarningsBrief'>;

if (Platform.OS === 'android' && UIManager.setLayoutAnimationEnabledExperimental) {
  UIManager.setLayoutAnimationEnabledExperimental(true);
}

const HEADER_SIDE_WIDTH = 100;
const HEADER_ACTION_HEIGHT = 36;

function sectionBorderColor(title: string): string {
  const t = title.toLowerCase();
  if (t.includes('guidance') || t.includes('management')) return colors.accentBlue;
  if (t.includes('risk')) return colors.accentAmber;
  if (t.includes('insider')) return colors.accentGreen;
  if (t.includes('watch')) return colors.textPrimary;
  return colors.border;
}

function bullets(content: string): string[] {
  return content
    .split(/\n+/)
    .map((l) => l.replace(/^[-•*\d.)]+\s*/, '').trim())
    .filter(Boolean);
}

function SectionCard({
  section,
  onCitation,
}: {
  section: EarningsBriefSection;
  onCitation: (r: Receipt) => void;
}) {
  const [open, setOpen] = useState(false);
  const lines = bullets(section.content);
  const receipts = section.receipts ?? [];
  const borderColor = sectionBorderColor(section.title);

  const toggle = () => {
    LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
    setOpen((v) => !v);
  };

  return (
    <View style={[styles.card, { borderLeftColor: borderColor }]}>
      <PressableScale style={styles.cardHeader} onPress={toggle}>
        <Text style={styles.cardTitle}>{section.title}</Text>
        <ChevronDown
          size={18}
          color={colors.textSecondary}
          style={{ transform: [{ rotate: open ? '180deg' : '0deg' }] }}
        />
      </PressableScale>
      {open ? (
        <View style={styles.cardBody}>
          {lines.map((b, i) => (
            <Text key={i} style={styles.bullet}>
              {b}
            </Text>
          ))}
          {receipts.length > 0 ? (
            <View style={styles.citeRow}>
              {receipts.slice(0, 4).map((r) => (
                <PressableScale key={r.chunk_id} style={styles.citePill} onPress={() => onCitation(r)}>
                  <Text style={styles.citePillText}>{r.section_name}</Text>
                </PressableScale>
              ))}
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

export function EarningsBriefScreen({ route, navigation }: Props) {
  const { ticker } = route.params;
  const { requireTrial } = useTrial();
  const [brief, setBrief] = useState<EarningsBrief | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedReceipt, setSelectedReceipt] = useState<Receipt | null>(null);

  const handleCitation = useCallback(
    (r: Receipt) => {
      const sectionSlug = (r.section_name || 'general').replace(/\s+/g, '_').toLowerCase();
      if (r.transcript_id || r.source_type === 'transcript') {
        navigation.navigate('TranscriptDetail', {
          ticker,
          transcriptId: r.transcript_id || r.chunk_id,
          highlightSection: sectionSlug,
        });
        return;
      }
      if (r.filing_id) {
        navigation.navigate('FilingDetail', {
          ticker,
          filingId: r.filing_id,
          highlight: r.section_name,
        });
        return;
      }
      setSelectedReceipt(r);
    },
    [navigation, ticker]
  );

  const openAskAi = useCallback(() => {
    if (!brief) return;
    const chatParams: ChatScreenParams = {
      ticker,
      autoFocus: true,
      filingLabel: `${ticker} Pre-Earnings Brief`,
      contextType: 'pre_earnings_brief',
      contextData: JSON.parse(JSON.stringify(brief)) as Record<string, unknown>,
      presentationModal: true,
    };
    const routeNames = navigation.getState().routeNames as string[];
    const hasChatRoute = routeNames.includes('Chat');
    if (hasChatRoute) {
      (navigation as { navigate: (screen: 'Chat', params: ChatScreenParams) => void }).navigate(
        'Chat',
        chatParams
      );
      return;
    }
    if (navigationRef.isReady()) {
      navigationRef.navigate('ContextChat', chatParams);
    }
  }, [navigation, ticker, brief]);

  const goBack = useCallback(() => {
    if (navigation.canGoBack()) {
      navigation.goBack();
      return;
    }
    if (navigationRef.isReady()) {
      navigationRef.navigate('Main', {
        screen: 'Home',
        params: {
          screen: 'CompanyProfile',
          params: { ticker, fromScreen: 'home' as const },
        },
      });
    }
  }, [navigation, ticker]);

  useLayoutEffect(() => {
    navigation.setOptions({
      headerTitleAlign: 'center',
      headerLeft: () => (
        <View style={styles.headerSide}>
          <PressableScale
            onPress={goBack}
            style={styles.headerActionBtn}
            enableHaptic={false}
          >
            <View style={styles.headerActionIcon}>
              <ChevronLeft size={20} color={colors.accentGreen} />
            </View>
            <Text style={styles.headerActionText}>Back</Text>
          </PressableScale>
        </View>
      ),
      headerRight: () => (
        <View style={[styles.headerSide, styles.headerSideRight]}>
          <PressableScale
            onPress={() => {
              if (!requireTrial(openAskAi)) return;
            }}
            style={styles.headerActionBtn}
            enableHaptic={false}
          >
            <View style={styles.headerActionIcon}>
              <Bot size={18} color={colors.accentGreen} />
            </View>
            <Text style={styles.headerActionText}>Ask AI</Text>
          </PressableScale>
        </View>
      ),
    });
  }, [navigation, goBack, openAskAi, requireTrial]);

  const loadBrief = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      setBrief(await companies.earningsBrief(ticker));
    } catch (err) {
      setBrief(null);
      setLoadError(
        formatApiError(err, 'Could not load earnings brief. Please try again.')
      );
    } finally {
      setLoading(false);
    }
  }, [ticker]);

  useEffect(() => {
    void loadBrief();
  }, [loadBrief]);

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.accentGreen} />
        <Text style={styles.loadingBriefText}>
          Preparing your pre-earnings brief…
        </Text>
      </View>
    );
  }

  if (!brief) {
    return (
      <View style={styles.centered}>
        <Text style={styles.errorText}>
          {loadError ?? 'Could not load earnings brief'}
        </Text>
        <PressableScale style={styles.retryBtn} onPress={() => void loadBrief()}>
          <Text style={styles.retryText}>Try Again</Text>
        </PressableScale>
      </View>
    );
  }

  const sections =
    brief.sections?.length > 0
      ? brief.sections
      : [brief.what_changed, brief.questions_to_answer, brief.key_metrics];

  const daysUntil = brief.earnings_date
    ? Math.max(
        0,
        Math.ceil(
          (new Date(brief.earnings_date).getTime() - Date.now()) / (1000 * 60 * 60 * 24)
        )
      )
    : null;

  const receiptText = selectedReceipt?.chunk_raw_text ?? '';
  const receiptHighlight = selectedReceipt
    ? chunkHighlightRange({
        textLength: receiptText.length,
        chunkCharStart: selectedReceipt.char_start,
        chunkCharEnd: selectedReceipt.char_end,
        sentenceCharStart: selectedReceipt.sentence_char_start,
        sentenceCharEnd: selectedReceipt.sentence_char_end,
      })
    : null;

  return (
    <>
      <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: spacing['3xl'] }}>
        <Text style={styles.companyName}>{brief.ticker}</Text>
        {daysUntil != null ? (
          <Text style={styles.countdown}>EARNINGS IN {daysUntil} DAYS</Text>
        ) : (
          <Text style={styles.countdown}>PRE-EARNINGS BRIEF</Text>
        )}
        <Text style={styles.sub}>
          Generated {new Date(brief.generated_at).toLocaleString()}
          {brief.cached ? ' · cached' : ''}
        </Text>

        <PressableScale
          style={styles.askAiCard}
          onPress={() => {
            if (!requireTrial(openAskAi)) return;
          }}
        >
          <Bot size={20} color={colors.accentGreen} />
          <View style={styles.askAiCardText}>
            <Text style={styles.askAiTitle}>Ask AI about this brief</Text>
            <Text style={styles.askAiSub}>
              Chat is scoped to {ticker} filings and earnings transcripts
            </Text>
          </View>
        </PressableScale>

        {sections.map((section, idx) => (
          <SectionCard key={idx} section={section} onCitation={handleCitation} />
        ))}

        <InvestmentDisclaimer style={{ marginTop: spacing.lg }} />
      </ScrollView>

      <Modal visible={selectedReceipt != null} animationType="slide" transparent>
        <Pressable style={styles.sheetOverlay} onPress={() => setSelectedReceipt(null)}>
          <Pressable style={styles.sheet} onPress={(e) => e.stopPropagation()}>
            <Text style={styles.sheetTitle}>{selectedReceipt?.section_name}</Text>
            {selectedReceipt ? (
              <HighlightedText
                text={receiptText}
                highlightStart={receiptHighlight?.start ?? 0}
                highlightEnd={receiptHighlight?.end ?? 0}
                style={styles.sheetBody}
                dimSurrounding
              />
            ) : null}
            <PressableScale onPress={() => setSelectedReceipt(null)}>
              <Text style={styles.sheetClose}>Close</Text>
            </PressableScale>
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  headerSide: {
    width: HEADER_SIDE_WIDTH,
    height: HEADER_ACTION_HEIGHT,
    justifyContent: 'center',
    marginLeft: Platform.OS === 'ios' ? -6 : 0,
  },
  headerSideRight: {
    alignItems: 'flex-end',
  },
  headerActionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    height: HEADER_ACTION_HEIGHT,
    paddingHorizontal: 8,
    gap: 4,
  },
  headerActionIcon: {
    width: 22,
    height: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerActionText: {
    fontSize: 17,
    lineHeight: 20,
    fontWeight: '600',
    color: colors.accentGreen,
    ...(Platform.OS === 'android' ? { includeFontPadding: false, textAlignVertical: 'center' as const } : {}),
  },
  askAiCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.lg,
  },
  askAiCardText: { flex: 1 },
  askAiTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  askAiSub: {
    ...typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  container: { flex: 1, backgroundColor: colors.background, padding: spacing.base },
  centered: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: colors.background,
    paddingHorizontal: spacing.xl,
  },
  loadingBriefText: {
    ...typography.caption,
    color: colors.textSecondary,
    marginTop: spacing.base,
    textAlign: 'center',
    paddingHorizontal: spacing.xl,
  },
  errorText: {
    ...typography.body,
    color: colors.textSecondary,
    textAlign: 'center',
    marginBottom: spacing.base,
  },
  retryBtn: {
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  retryText: {
    color: colors.accentGreen,
    fontWeight: '600',
    fontSize: 16,
    lineHeight: 20,
    textAlign: 'center',
    ...(Platform.OS === 'android' ? { includeFontPadding: false } : {}),
  },
  companyName: {
    fontSize: 28,
    fontWeight: '700',
    color: colors.textPrimary,
    letterSpacing: -0.4,
  },
  countdown: {
    ...typography.label,
    fontSize: 12,
    marginTop: spacing.sm,
    marginBottom: spacing.xs,
  },
  sub: {
    ...typography.caption,
    color: colors.textSecondary,
    marginBottom: spacing.lg,
  },
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
    borderLeftWidth: 4,
    overflow: 'hidden',
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: spacing.base,
  },
  cardTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.textPrimary,
    flex: 1,
    paddingRight: spacing.sm,
  },
  cardBody: {
    paddingHorizontal: spacing.base,
    paddingBottom: spacing.base,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  bullet: {
    ...typography.body,
    lineHeight: 24,
    marginBottom: spacing.sm,
    color: colors.textSecondary,
  },
  citeRow: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs, marginTop: spacing.sm },
  citePill: {
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: spacing.sm,
    paddingVertical: 6,
    borderRadius: radius.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  citePillText: {
    fontSize: 11,
    fontWeight: '600',
    color: colors.accentGreen,
    lineHeight: 14,
    ...(Platform.OS === 'android' ? { includeFontPadding: false } : {}),
  },
  sheetOverlay: {
    flex: 1,
    backgroundColor: colors.overlay,
    justifyContent: 'flex-end',
  },
  sheet: {
    backgroundColor: colors.cardBackground,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    padding: spacing.lg,
    maxHeight: '70%',
    borderWidth: 1,
    borderColor: colors.border,
  },
  sheetTitle: { ...typography.title, fontSize: 18, marginBottom: spacing.sm },
  sheetBody: { ...typography.body, lineHeight: 22 },
  sheetClose: {
    ...typography.body,
    fontWeight: '600',
    color: colors.accentGreen,
    textAlign: 'center',
    marginTop: spacing.lg,
  },
});
