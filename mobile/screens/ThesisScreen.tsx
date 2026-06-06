import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Modal,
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

import { thesis } from '../api/client';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useLiveStockPrices } from '../hooks/useLiveStockPrices';
import type { RootStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<RootStackParamList, 'Thesis'>;

export function ThesisScreen({ navigation, route }: Props) {
  const insets = useSafeAreaInsets();
  const { ticker, companyName } = route.params;
  const symbol = ticker.toUpperCase();
  const { prices } = useLiveStockPrices([symbol]);
  const stock = prices[symbol];

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [saved, setSaved] = useState(false);
  const [whyOwn, setWhyOwn] = useState('');
  const [priceTarget, setPriceTarget] = useState('');
  const [assumptions, setAssumptions] = useState<string[]>(['']);
  const [exitConditions, setExitConditions] = useState('');
  const [conviction, setConviction] = useState(3);
  const [analysisModal, setAnalysisModal] = useState(false);
  const [analysisText, setAnalysisText] = useState('');
  const [alignment, setAlignment] = useState<'supports' | 'challenges' | 'neutral'>('neutral');

  useEffect(() => {
    void (async () => {
      try {
        const data = await thesis.get(symbol);
        if (data.exists) {
          setWhyOwn(data.why_own ?? '');
          setPriceTarget(data.price_target != null ? String(data.price_target) : '');
          setAssumptions(
            data.key_assumptions?.length ? data.key_assumptions : ['']
          );
          setExitConditions(data.exit_conditions ?? '');
          setConviction(data.conviction_level ?? 3);
        }
      } catch {
        /* new thesis */
      } finally {
        setLoading(false);
      }
    })();
  }, [symbol]);

  const addAssumption = () => {
    if (assumptions.length >= 5) return;
    setAssumptions((prev) => [...prev, '']);
  };

  const updateAssumption = (index: number, value: string) => {
    setAssumptions((prev) => prev.map((a, i) => (i === index ? value : a)));
  };

  const save = async () => {
    setSaving(true);
    try {
      await thesis.save(symbol, {
        why_own: whyOwn.trim() || null,
        price_target: priceTarget.trim() ? parseFloat(priceTarget) : null,
        key_assumptions: assumptions.map((a) => a.trim()).filter(Boolean),
        exit_conditions: exitConditions.trim() || null,
        conviction_level: conviction,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch {
      Alert.alert('Error', 'Could not save your thesis. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const analyze = async () => {
    setAnalyzing(true);
    try {
      const res = await thesis.analyze(symbol);
      setAnalysisText(res.analysis);
      setAlignment(res.alignment);
      setAnalysisModal(true);
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'response' in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : null;
      Alert.alert('Analysis unavailable', msg ?? 'Save a thesis first, then try again.');
    } finally {
      setAnalyzing(false);
    }
  };

  if (loading) {
    return (
      <View style={[styles.centered, { paddingTop: insets.top }]}>
        <ActivityIndicator color={colors.accentGreen} size="large" />
      </View>
    );
  }

  const alignmentColor =
    alignment === 'supports'
      ? colors.accentGreen
      : alignment === 'challenges'
        ? colors.danger
        : colors.textSecondary;

  return (
    <View style={[styles.flex, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <PressableScale onPress={() => navigation.goBack()} style={styles.backBtn}>
          <Ionicons name="arrow-back" size={22} color={colors.textPrimary} />
        </PressableScale>
        <View style={styles.headerCenter}>
          <Text style={styles.ticker}>{symbol}</Text>
          <Text style={styles.companyName} numberOfLines={1}>
            {companyName ?? 'Investment thesis'}
          </Text>
        </View>
        <View style={styles.backBtn} />
      </View>

      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.card}>
          <Text style={styles.cardLabel}>CONVICTION LEVEL</Text>
          <View style={styles.convictionRow}>
            {[1, 2, 3, 4, 5].map((level) => (
              <TouchableOpacity key={level} onPress={() => setConviction(level)}>
                <Ionicons
                  name={level <= conviction ? 'bookmark' : 'bookmark-outline'}
                  size={28}
                  color={level <= conviction ? colors.accentAmber : colors.textTertiary}
                />
              </TouchableOpacity>
            ))}
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardLabel}>WHY I OWN THIS</Text>
          <TextInput
            style={styles.textArea}
            placeholder="Why did you buy this stock? What is your core thesis?"
            placeholderTextColor={colors.textTertiary}
            value={whyOwn}
            onChangeText={setWhyOwn}
            multiline
          />
        </View>

        <View style={styles.card}>
          <Text style={styles.cardLabel}>PRICE TARGET</Text>
          <TextInput
            style={styles.input}
            placeholder="e.g. 350"
            placeholderTextColor={colors.textTertiary}
            value={priceTarget}
            onChangeText={setPriceTarget}
            keyboardType="decimal-pad"
          />
          {stock ? (
            <Text style={styles.refPrice}>
              Current price: ${stock.price.toFixed(2)} ({stock.isUp ? '+' : '-'}
              {Math.abs(stock.changePercent).toFixed(1)}%)
            </Text>
          ) : null}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardLabel}>KEY ASSUMPTIONS</Text>
          {assumptions.map((assumption, index) => (
            <TextInput
              key={index}
              style={[styles.input, { marginBottom: spacing.sm }]}
              placeholder="One sentence that must stay true for your thesis"
              placeholderTextColor={colors.textTertiary}
              value={assumption}
              onChangeText={(v) => updateAssumption(index, v)}
            />
          ))}
          {assumptions.length < 5 ? (
            <TouchableOpacity onPress={addAssumption} style={styles.addBtn}>
              <Text style={styles.addBtnText}>+ Add assumption</Text>
            </TouchableOpacity>
          ) : null}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardLabel}>EXIT CONDITIONS</Text>
          <TextInput
            style={styles.textArea}
            placeholder="What would make you sell this position?"
            placeholderTextColor={colors.textTertiary}
            value={exitConditions}
            onChangeText={setExitConditions}
            multiline
          />
        </View>

        <TouchableOpacity
          style={styles.secondaryBtn}
          onPress={() => void analyze()}
          disabled={analyzing}
        >
          {analyzing ? (
            <ActivityIndicator color={colors.accentAmber} />
          ) : (
            <Text style={styles.secondaryBtnText}>Analyze Against Filings</Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.primaryBtn}
          onPress={() => void save()}
          disabled={saving}
        >
          {saving ? (
            <ActivityIndicator color={colors.background} />
          ) : (
            <Text style={styles.primaryBtnText}>
              {saved ? 'Saved ✓' : 'Save Thesis'}
            </Text>
          )}
        </TouchableOpacity>
      </ScrollView>

      <Modal visible={analysisModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <Text style={[styles.modalAlignment, { color: alignmentColor }]}>
              {alignment.toUpperCase()}
            </Text>
            <ScrollView style={styles.modalScroll}>
              <Text style={styles.modalText}>{analysisText}</Text>
            </ScrollView>
            <TouchableOpacity
              style={styles.primaryBtn}
              onPress={() => setAnalysisModal(false)}
            >
              <Text style={styles.primaryBtnText}>Close</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.background },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.sm,
    paddingBottom: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  backBtn: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  headerCenter: { flex: 1, alignItems: 'center' },
  ticker: { fontSize: 20, fontWeight: '800', color: colors.accentGreen },
  companyName: { fontSize: 13, color: colors.textSecondary, marginTop: 2 },
  scroll: { padding: spacing.base, paddingBottom: spacing['4xl'], gap: spacing.md },
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.base,
  },
  cardLabel: {
    ...typography.micro,
    color: colors.textTertiary,
    letterSpacing: 1,
    marginBottom: spacing.md,
  },
  convictionRow: { flexDirection: 'row', gap: spacing.sm },
  input: {
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingHorizontal: spacing.md,
    paddingVertical: 12,
    color: colors.textPrimary,
    fontSize: 15,
  },
  textArea: {
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    color: colors.textPrimary,
    fontSize: 15,
    minHeight: 120,
    textAlignVertical: 'top',
    lineHeight: 22,
  },
  refPrice: { ...typography.caption, color: colors.textSecondary, marginTop: spacing.sm },
  addBtn: { paddingVertical: spacing.sm },
  addBtnText: { color: colors.accentGreen, fontWeight: '600' },
  secondaryBtn: {
    borderWidth: 1,
    borderColor: colors.accentAmber,
    borderRadius: radius.md,
    paddingVertical: 14,
    alignItems: 'center',
    backgroundColor: 'rgba(255, 184, 0, 0.08)',
  },
  secondaryBtnText: { color: colors.accentAmber, fontWeight: '700' },
  primaryBtn: {
    backgroundColor: colors.accentGreen,
    borderRadius: radius.md,
    paddingVertical: 16,
    alignItems: 'center',
  },
  primaryBtnText: { color: colors.background, fontWeight: '700', fontSize: 16 },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.6)',
    justifyContent: 'flex-end',
  },
  modalCard: {
    backgroundColor: colors.cardBackground,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
    padding: spacing.lg,
    maxHeight: '80%',
  },
  modalAlignment: {
    fontSize: 13,
    fontWeight: '800',
    letterSpacing: 1.5,
    marginBottom: spacing.md,
    textAlign: 'center',
  },
  modalScroll: { marginBottom: spacing.lg },
  modalText: { ...typography.body, color: colors.textPrimary, lineHeight: 24 },
});
