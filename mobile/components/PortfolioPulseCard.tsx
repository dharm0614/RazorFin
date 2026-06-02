import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';

import type { PortfolioPulse } from '../api/types';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { PressableScale } from './ui/PressableScale';

interface Props {
  pulse: PortfolioPulse;
  onPressChanges?: () => void;
  onPressEarnings?: () => void;
}

export function PortfolioPulseCard({ pulse, onPressChanges, onPressEarnings }: Props) {
  const { total_companies, material_changes, upcoming_earnings } = pulse;
  if (total_companies === 0) return null;

  const hasChanges = material_changes > 0;
  const statusLine = hasChanges
    ? `${material_changes} ${material_changes === 1 ? 'company needs' : 'companies need'} attention`
    : 'All clear';

  return (
    <View style={[styles.outer, hasChanges && styles.outerGlow]}>
      <LinearGradient
        colors={[colors.cardBackground, colors.cardGradientEnd]}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={styles.gradient}
      >
        <Text style={styles.companiesCount}>
          {total_companies} {total_companies === 1 ? 'company' : 'companies'} monitored
        </Text>
        <Text style={[styles.statusLine, hasChanges && styles.statusAttention]}>
          {statusLine}
        </Text>

        <View style={styles.statsRow}>
          <Stat label="Monitored" value={total_companies} valueColor={colors.textPrimary} />
          <PressableScale
            style={styles.statTap}
            onPress={onPressChanges}
            disabled={!onPressChanges}
          >
            <Stat
              label="Material changes"
              value={material_changes}
              valueColor={hasChanges ? colors.accentAmber : colors.accentGreen}
            />
          </PressableScale>
          <PressableScale
            style={styles.statTap}
            onPress={onPressEarnings}
            disabled={!onPressEarnings}
          >
            <Stat
              label="Earnings soon"
              value={upcoming_earnings}
              valueColor={colors.accentBlue}
            />
          </PressableScale>
        </View>
      </LinearGradient>
    </View>
  );
}

function Stat({
  label,
  value,
  valueColor,
}: {
  label: string;
  value: number;
  valueColor: string;
}) {
  return (
    <View style={styles.stat}>
      <Text style={[styles.statValue, { color: valueColor }]}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  outer: {
    borderRadius: radius.lg,
    marginBottom: spacing.base,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: colors.border,
  },
  outerGlow: {
    ...shadows.glowAmber,
    borderColor: 'rgba(255, 184, 0, 0.25)',
  },
  gradient: {
    padding: spacing.lg,
  },
  companiesCount: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.textPrimary,
    letterSpacing: -0.3,
  },
  statusLine: {
    ...typography.caption,
    color: colors.accentGreen,
    marginTop: 4,
    marginBottom: spacing.lg,
    fontWeight: '500',
  },
  statusAttention: {
    color: colors.accentAmber,
  },
  statsRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.md,
  },
  statTap: { flex: 1, alignItems: 'center' },
  stat: { alignItems: 'center', flex: 1 },
  statValue: {
    fontSize: 28,
    fontWeight: '700',
    letterSpacing: -0.5,
  },
  statLabel: {
    ...typography.micro,
    color: colors.textSecondary,
    marginTop: 4,
    textAlign: 'center',
    fontWeight: '400',
  },
});
