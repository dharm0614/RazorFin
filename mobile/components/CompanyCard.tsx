import React from 'react';
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import type { StockPriceData } from '../api/stockPrices';
import { COLORS } from '../config';
import { HealthBattery } from './HealthBattery';

export interface CompanyCardData {
  ticker: string;
  company_name: string | null;
  health_score: number | null;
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

  return (
    <TouchableOpacity style={styles.card} onPress={onPress} activeOpacity={0.7}>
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
          <ActivityIndicator size="small" color={COLORS.primary} />
        ) : stock ? (
          <>
            <Text style={styles.price}>${stock.price.toFixed(2)}</Text>
            <View style={styles.changeRow}>
              <Ionicons
                name={stock.isUp ? 'arrow-up' : 'arrow-down'}
                size={14}
                color={stock.isUp ? COLORS.green : COLORS.red}
              />
              <Text
                style={[styles.change, { color: stock.isUp ? COLORS.green : COLORS.red }]}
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
        <HealthBattery score={score} />
      ) : (
        <View style={styles.batteryPlaceholder} />
      )}
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 10,
    gap: 8,
  },
  left: { flex: 1, minWidth: 0 },
  center: {
    alignItems: 'flex-end',
    marginRight: 8,
    minWidth: 88,
    minHeight: 40,
    justifyContent: 'center',
  },
  ticker: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  name: { fontSize: 14, color: COLORS.gray600, marginTop: 2 },
  price: { fontSize: 18, fontWeight: '700', color: COLORS.text },
  changeRow: { flexDirection: 'row', alignItems: 'center', gap: 2, marginTop: 2 },
  change: { fontSize: 13, fontWeight: '600' },
  building: { fontSize: 14, color: COLORS.gray600, fontWeight: '600' },
  batteryPlaceholder: { width: 40 },
});
