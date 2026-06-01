import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { PortfolioPulse } from '../api/types';
import { colors, radius, spacing, typography } from '../constants/theme';
import { PressableScale } from './ui/PressableScale';

interface Props {
  pulse: PortfolioPulse;
  onPressChanges?: () => void;
  onPressEarnings?: () => void;
}

export function PortfolioPulseCard({ pulse, onPressChanges, onPressEarnings }: Props) {
  const { total_companies, filed_recently, material_changes, upcoming_earnings } = pulse;
  if (total_companies === 0) return null;

  return (
    <View style={styles.card}>
      <Text style={styles.title}>Portfolio pulse</Text>
      <Text style={styles.summary}>
        {filed_recently} of {total_companies} companies filed recently.{' '}
        {material_changes} had material changes.{' '}
        {upcoming_earnings} {upcoming_earnings === 1 ? 'has' : 'have'} earnings in 14 days.
      </Text>
      <View style={styles.row}>
        <Stat label="Recent filings" value={filed_recently} />
        <PressableScale style={styles.statTap} onPress={onPressChanges} disabled={!onPressChanges}>
          <Stat label="Material changes" value={material_changes} highlight />
        </PressableScale>
        <PressableScale style={styles.statTap} onPress={onPressEarnings} disabled={!onPressEarnings}>
          <Stat label="Earnings soon" value={upcoming_earnings} />
        </PressableScale>
      </View>
    </View>
  );
}

function Stat({ label, value, highlight }: { label: string; value: number; highlight?: boolean }) {
  return (
    <View style={styles.stat}>
      <Text style={[styles.statValue, highlight && value > 0 && styles.statHighlight]}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.base,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  title: { ...typography.title, fontSize: 17, marginBottom: spacing.xs },
  summary: { ...typography.caption, color: colors.textSecondary, lineHeight: 20, marginBottom: spacing.md },
  row: { flexDirection: 'row', justifyContent: 'space-between' },
  statTap: { flex: 1, alignItems: 'center' },
  stat: { alignItems: 'center', flex: 1 },
  statValue: { fontSize: 22, fontWeight: '700', color: colors.textPrimary },
  statHighlight: { color: colors.warning },
  statLabel: { ...typography.micro, color: colors.textTertiary, marginTop: 4, textAlign: 'center' },
});
