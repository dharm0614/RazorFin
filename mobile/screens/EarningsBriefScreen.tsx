import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { companies } from '../api/client';
import type { EarningsBrief, EarningsBriefSection, Receipt } from '../api/types';
import { InvestmentDisclaimer } from '../components/InvestmentDisclaimer';
import { HighlightedText } from '../components/HighlightedText';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { HomeStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<HomeStackParamList, 'EarningsBrief'>;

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
  const lines = bullets(section.content);
  const receipts = section.receipts ?? [];
  return (
    <View style={styles.card}>
      <Text style={styles.cardTitle}>{section.title}</Text>
      {lines.map((b, i) => (
        <Text key={i} style={styles.bullet}>
          • {b}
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
  );
}

export function EarningsBriefScreen({ route }: Props) {
  const { ticker } = route.params;
  const [brief, setBrief] = useState<EarningsBrief | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedReceipt, setSelectedReceipt] = useState<Receipt | null>(null);

  useEffect(() => {
    (async () => {
      try {
        setBrief(await companies.earningsBrief(ticker));
      } catch {
        setBrief(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [ticker]);

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.primaryDark} />
      </View>
    );
  }

  if (!brief) {
    return (
      <View style={styles.centered}>
        <Text style={typography.body}>Could not load earnings brief</Text>
      </View>
    );
  }

  const sections =
    brief.sections?.length > 0
      ? brief.sections
      : [brief.what_changed, brief.questions_to_answer, brief.key_metrics];

  return (
    <>
      <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: spacing['3xl'] }}>
        <Text style={styles.title}>{brief.ticker}</Text>
        <Text style={styles.sub}>
          Pre-earnings brief · {new Date(brief.generated_at).toLocaleString()}
          {brief.earnings_date
            ? ` · Earnings ${new Date(brief.earnings_date).toLocaleDateString()}`
            : ''}
          {brief.cached ? ' · cached' : ''}
        </Text>

        {sections.map((section, idx) => (
          <SectionCard key={idx} section={section} onCitation={setSelectedReceipt} />
        ))}

        <InvestmentDisclaimer style={{ marginTop: spacing.lg }} />
      </ScrollView>

      <Modal visible={selectedReceipt != null} animationType="slide" transparent>
        <Pressable style={styles.sheetOverlay} onPress={() => setSelectedReceipt(null)}>
          <Pressable style={styles.sheet} onPress={(e) => e.stopPropagation()}>
            <Text style={styles.sheetTitle}>{selectedReceipt?.section_name}</Text>
            {selectedReceipt ? (
              <HighlightedText
                text={selectedReceipt.chunk_raw_text}
                highlightStart={selectedReceipt.sentence_char_start}
                highlightEnd={selectedReceipt.sentence_char_end}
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
  container: { flex: 1, backgroundColor: colors.backgroundSubtle, padding: spacing.base },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  title: { ...typography.title, fontSize: 26 },
  sub: { ...typography.caption, color: colors.textSecondary, marginBottom: spacing.base, marginTop: 4 },
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  cardTitle: { fontSize: 17, fontWeight: '700', marginBottom: spacing.sm, color: colors.textPrimary },
  bullet: { ...typography.body, lineHeight: 22, marginBottom: spacing.sm, color: colors.textSecondary },
  citeRow: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs, marginTop: spacing.sm },
  citePill: {
    backgroundColor: colors.citationBg,
    paddingHorizontal: spacing.sm,
    paddingVertical: 4,
    borderRadius: radius.full,
  },
  citePillText: { fontSize: 12, fontWeight: '600', color: colors.citationText },
  sheetOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.4)',
    justifyContent: 'flex-end',
  },
  sheet: {
    backgroundColor: colors.background,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    padding: spacing.lg,
    maxHeight: '70%',
  },
  sheetTitle: { ...typography.title, fontSize: 18, marginBottom: spacing.sm },
  sheetBody: { ...typography.body, lineHeight: 22 },
  sheetClose: {
    ...typography.body,
    fontWeight: '600',
    color: colors.primaryDark,
    textAlign: 'center',
    marginTop: spacing.lg,
  },
});
