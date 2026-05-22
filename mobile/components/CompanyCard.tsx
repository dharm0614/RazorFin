import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import type { StockPriceData } from '../api/stockPrices';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { healthColor } from '../utils/healthScore';
import { PressableScale } from './ui/PressableScale';
import { HealthBattery } from './HealthBattery';

export interface CompanyCardData {
  ticker: string;
  company_name: string | null;
  health_score: number | null;
  health_score_label?: string | null;
  health_score_color?: string | null;
  build_status?: string | null;
}

interface Props {
  item: CompanyCardData;
  onPress: () => void;
  stock?: StockPriceData | null;
  priceLoading?: boolean;
}

export function CompanyCard({ item, onPress, stock, priceLoading = false }: Props) {
  const isBuilding = item.build_status === 'building';
  const score = item.health_score ?? 0;
  const accent =
    item.health_score != null
      ? healthColor(score, item.health_score_color)
      : colors.border;

  return (
    <PressableScale
      style={[styles.card, { borderLeftColor: accent }]}
      onPress={onPress}
      scaleTo={0.98}
    >
      <View style={styles.left}>
        <Text style={styles.ticker}>{item.ticker}</Text>
        <Text style={styles.name} numberOfLines={1}>
          {item.company_name ?? '—'}
        </Text>
      </View>
      <View style={styles.center}>
        {isBuilding ? (
          <Text style={styles.building}>Building…</Text>
        ) : priceLoading ? (
          <ActivityIndicator size="small" color={colors.primaryDark} />
        ) : stock ? (
          <>
            <Text style={styles.price}>${stock.price.toFixed(2)}</Text>
            <View style={styles.changeRow}>
              <Ionicons
                name={stock.isUp ? 'arrow-up' : 'arrow-down'}
                size={13}
                color={stock.isUp ? colors.success : colors.danger}
              />
              <Text
                style={[
                  styles.change,
                  { color: stock.isUp ? colors.success : colors.danger },
                ]}
              >
                {stock.isUp ? '+' : ''}
                {stock.changePercent.toFixed(1)}%
              </Text>
            </View>
          </>
        ) : (
          <Text style={styles.price}>—</Text>
        )}
      </View>
      {item.health_score != null ? (
        <HealthBattery
          score={score}
          label={item.health_score_label}
          colorToken={item.health_score_color}
        />
      ) : (
        <View style={styles.batteryPlaceholder} />
      )}
    </PressableScale>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.borderLight,
    borderLeftWidth: 3,
    padding: spacing.base,
    marginHorizontal: spacing.base,
    marginVertical: 5,
    ...shadows.card,
  },
  left: { flex: 1, minWidth: 0 },
  center: {
    alignItems: 'flex-end',
    marginRight: spacing.sm,
    minWidth: 88,
    minHeight: 40,
    justifyContent: 'center',
  },
  ticker: {
    ...typography.title,
    fontSize: 20,
    fontWeight: '700',
  },
  name: {
    ...typography.caption,
    color: colors.textTertiary,
    marginTop: 2,
  },
  price: {
    fontSize: 20,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  changeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
    marginTop: 2,
  },
  change: {
    fontSize: 13,
    fontWeight: '600',
  },
  building: {
    ...typography.caption,
    fontWeight: '600',
  },
  batteryPlaceholder: { width: 56 },
});
