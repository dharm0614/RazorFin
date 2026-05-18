import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { companies } from '../api/client';
import type { EarningsBrief } from '../api/types';
import { COLORS } from '../config';
import type { HomeStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<HomeStackParamList, 'EarningsBrief'>;

function bullets(content: string): string[] {
  return content
    .split(/\n+/)
    .map((l) => l.replace(/^[-•*]\s*/, '').trim())
    .filter(Boolean);
}

export function EarningsBriefScreen({ route }: Props) {
  const { ticker } = route.params;
  const [brief, setBrief] = useState<EarningsBrief | null>(null);
  const [loading, setLoading] = useState(true);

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
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  if (!brief) {
    return (
      <View style={styles.centered}>
        <Text>Could not load earnings brief</Text>
      </View>
    );
  }

  return (
    <ScrollView style={styles.container}>
      <Text style={styles.title}>{brief.ticker}</Text>
      <Text style={styles.sub}>
        Pre-earnings brief · {new Date(brief.generated_at).toLocaleString()}
        {brief.cached ? ' (cached)' : ''}
      </Text>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>{brief.what_changed.title}</Text>
        {bullets(brief.what_changed.content).map((b, i) => (
          <Text key={i} style={styles.bullet}>
            • {b}
          </Text>
        ))}
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>{brief.questions_to_answer.title}</Text>
        {bullets(brief.questions_to_answer.content).map((b, i) => (
          <Text key={i} style={styles.bullet}>
            • {b}
          </Text>
        ))}
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>{brief.key_metrics.title}</Text>
        {bullets(brief.key_metrics.content).map((b, i) => (
          <Text key={i} style={styles.bullet}>
            • {b}
          </Text>
        ))}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 16 },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  title: { fontSize: 26, fontWeight: '800', color: COLORS.primary },
  sub: { color: COLORS.gray600, marginBottom: 16, marginTop: 4 },
  card: { backgroundColor: COLORS.white, borderRadius: 12, padding: 16, marginBottom: 12 },
  cardTitle: { fontSize: 17, fontWeight: '700', marginBottom: 10 },
  bullet: { fontSize: 15, lineHeight: 22, marginBottom: 8, color: COLORS.text },
});
