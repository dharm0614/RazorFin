import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import { alerts } from '../api/client';
import type { AlertDetail, Receipt } from '../api/types';
import { HighlightedText } from '../components/HighlightedText';
import { COLORS } from '../config';
import type { HomeStackParamList } from '../navigation/types';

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

export function AlertDetailScreen({ route, navigation }: Props) {
  const { alertId, ticker } = route.params;
  const [alert, setAlert] = useState<AlertDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeReceiptIndex, setActiveReceiptIndex] = useState(0);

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

  const activeReceipt = alert?.receipts[activeReceiptIndex];
  const newText = alert?.new_text ?? '';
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
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  if (!alert) {
    return (
      <View style={styles.centered}>
        <Text>Alert not found</Text>
      </View>
    );
  }

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: 40 }}>
      <View style={styles.section}>
        <Text style={styles.ticker}>{alert.ticker}</Text>
        <Text style={styles.meta}>
          {alert.filing_type} · {alert.alert_type}
        </Text>
        <Text style={styles.summary}>{alert.summary}</Text>
        <View style={styles.row}>
          <TouchableOpacity style={styles.outlineBtn} onPress={() => Linking.openURL(secUrl)}>
            <Text style={styles.outlineBtnText}>View Original Filing</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.primaryBtn}
            onPress={() =>
              navigation.navigate('Chat', {
                ticker: ticker ?? alert.ticker ?? '',
                initialQuestion: `Explain this alert: ${alert.summary?.slice(0, 120)}`,
              })
            }
          >
            <Text style={styles.primaryBtnText}>Ask AI</Text>
          </TouchableOpacity>
        </View>
      </View>

      <Text style={styles.sectionTitle}>Receipts</Text>
      <View style={[styles.textBlock, styles.oldBlock]}>
        <Text style={styles.blockLabel}>Previous filing</Text>
        <Text style={styles.bodyText}>{alert.old_text ?? '—'}</Text>
      </View>
      <View style={[styles.textBlock, styles.newBlock]}>
        <Text style={styles.blockLabel}>Current filing</Text>
        {newText ? (
          <HighlightedText
            text={newText}
            highlightStart={highlight.start}
            highlightEnd={highlight.end}
            style={styles.bodyText}
          />
        ) : (
          <Text style={styles.bodyText}>—</Text>
        )}
      </View>

      {alert.receipts.length > 1 && (
        <>
          <Text style={styles.sectionTitle}>Related receipts</Text>
          {alert.receipts.map((r, i) => (
            <TouchableOpacity
              key={r.chunk_id}
              style={[styles.receiptCard, i === activeReceiptIndex && styles.receiptActive]}
              onPress={() => setActiveReceiptIndex(i)}
            >
              <Text style={styles.receiptTitle}>{r.section_name}</Text>
              <Text style={styles.receiptMeta}>Page {r.page_number}</Text>
              <Text numberOfLines={2} style={styles.receiptPreview}>
                {r.sentence_text || r.chunk_raw_text.slice(0, 120)}
              </Text>
            </TouchableOpacity>
          ))}
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100 },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  section: { backgroundColor: COLORS.white, padding: 16, marginBottom: 12 },
  ticker: { fontSize: 24, fontWeight: '800' },
  meta: { color: COLORS.gray600, marginTop: 4 },
  summary: { marginTop: 12, fontSize: 16, lineHeight: 24 },
  row: { flexDirection: 'row', gap: 8, marginTop: 16 },
  outlineBtn: { flex: 1, borderWidth: 1, borderColor: COLORS.primary, padding: 12, borderRadius: 8, alignItems: 'center' },
  outlineBtnText: { color: COLORS.primary, fontWeight: '600' },
  primaryBtn: { flex: 1, backgroundColor: COLORS.primary, padding: 12, borderRadius: 8, alignItems: 'center' },
  primaryBtnText: { color: COLORS.white, fontWeight: '600' },
  sectionTitle: { fontSize: 16, fontWeight: '700', marginHorizontal: 16, marginBottom: 8 },
  textBlock: { marginHorizontal: 16, marginBottom: 12, padding: 12, borderRadius: 10 },
  oldBlock: { backgroundColor: COLORS.oldTextBg },
  newBlock: { backgroundColor: COLORS.newTextBg },
  blockLabel: { fontSize: 12, fontWeight: '700', marginBottom: 8, color: COLORS.gray600 },
  bodyText: { fontSize: 15, lineHeight: 22 },
  receiptCard: { backgroundColor: COLORS.white, marginHorizontal: 16, marginBottom: 8, padding: 12, borderRadius: 10, borderWidth: 1, borderColor: COLORS.gray200 },
  receiptActive: { borderColor: COLORS.primary, borderWidth: 2 },
  receiptTitle: { fontWeight: '700' },
  receiptMeta: { fontSize: 12, color: COLORS.gray600 },
  receiptPreview: { marginTop: 6, color: COLORS.gray600 },
});
