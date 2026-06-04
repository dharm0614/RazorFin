import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { companies } from '../api/client';
import type { TranscriptDetail, TranscriptTurn } from '../api/types';
import { COLORS } from '../config';
import type { HomeStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<HomeStackParamList, 'TranscriptDetail'>;
type Tab = 'prepared' | 'qa';

export function TranscriptDetailScreen({ route, navigation }: Props) {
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

  const turns = useMemo(() => {
    if (!detail) return [];
    const section = tab === 'prepared' ? 'prepared_remarks' : 'qa_section';
    const filtered = detail.turns.filter((t) => t.section_name === section);
    if (filtered.length > 0) return filtered;
    const fallback = tab === 'prepared' ? detail.prepared_remarks : detail.qa_section;
    if (!fallback) return [];
    return [{ speaker_name: null, speaker_title: null, section_name: section, text: fallback }];
  }, [detail, tab]);

  const openChat = (turn: TranscriptTurn) => {
    const question = `Using this earnings call excerpt, what should investors take away?\n\n${turn.text.slice(0, 1500)}`;
    navigation.navigate('Chat', { ticker, initialQuestion: question });
  };

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  if (!detail) {
    return (
      <View style={styles.centered}>
        <Text>Transcript not found</Text>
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
    <View style={styles.container}>
      <Text style={styles.heading}>{detail.company_name ?? ticker}</Text>
      <Text style={styles.subheading}>{label} · {detail.call_type}</Text>

      <View style={styles.tabs}>
        <TouchableOpacity
          style={[styles.tab, tab === 'prepared' && styles.tabActive]}
          onPress={() => setTab('prepared')}
        >
          <Text style={[styles.tabText, tab === 'prepared' && styles.tabTextActive]}>
            Prepared Remarks
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tab, tab === 'qa' && styles.tabActive]}
          onPress={() => setTab('qa')}
        >
          <Text style={[styles.tabText, tab === 'qa' && styles.tabTextActive]}>Q&A</Text>
        </TouchableOpacity>
      </View>

      <ScrollView contentContainerStyle={styles.scroll}>
        {turns.map((turn, i) => (
          <TouchableOpacity
            key={`${turn.speaker_name}-${i}`}
            style={styles.turnCard}
            onPress={() => openChat(turn)}
            activeOpacity={0.9}
          >
            {turn.speaker_name ? (
              <Text style={styles.speaker}>{turn.speaker_name}</Text>
            ) : null}
            {turn.speaker_title ? (
              <Text style={styles.speakerTitle}>{turn.speaker_title}</Text>
            ) : null}
            <Text style={styles.turnText}>{turn.text}</Text>
            <Text style={styles.askAi}>Tap to ask AI about this passage</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 16 },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  heading: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  subheading: { fontSize: 14, color: COLORS.gray600, marginBottom: 12 },
  tabs: { flexDirection: 'row', marginBottom: 12, gap: 8 },
  tab: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 10,
    backgroundColor: COLORS.white,
    alignItems: 'center',
  },
  tabActive: { backgroundColor: COLORS.splash },
  tabText: { fontWeight: '600', color: COLORS.gray600 },
  tabTextActive: { color: COLORS.white },
  scroll: { paddingBottom: 32 },
  turnCard: {
    backgroundColor: COLORS.white,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
  },
  speaker: { fontSize: 16, fontWeight: '800', color: COLORS.splash },
  speakerTitle: { fontSize: 13, color: COLORS.gray600, marginBottom: 8 },
  turnText: { fontSize: 15, lineHeight: 22, color: COLORS.text },
  askAi: { marginTop: 10, fontSize: 12, color: COLORS.primary, fontWeight: '600' },
});
