import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { TrendingDown, TrendingUp, X } from 'lucide-react-native';

import type { StockPriceData } from '../api/stockPrices';
import { colors, radius, spacing, typography } from '../constants/theme';
import { filingActivityStatus } from '../utils/filingActivity';
import { PressableScale } from './ui/PressableScale';
import { GlowingDot } from './ui/GlowingDot';
import { AnimatedNumber } from './ui/AnimatedNumber';
import { Shimmer } from './ui/Shimmer';

export interface CompanyCardData {
  ticker: string;
  company_name: string | null;
  last_filing_date?: string | null;
  last_filing_type?: string | null;
  material_changes_detected?: boolean;
  unread_changes?: boolean;
  latest_filing_alert_id?: string | null;
  latest_filing_id?: string | null;
  build_status?: string | null;
  data_status?: string | null;
  change_summary?: string | null;
  conviction_level?: number | null;
}

interface Props {
  item: CompanyCardData;
  onPress: () => void;
  onPressChanges?: () => void;
  onPressFiling?: () => void;
  onRemove?: () => void;
  stock?: StockPriceData | null;
  priceLoading?: boolean;
  watchlistMode?: boolean;
}

function dotVariant(
  status: ReturnType<typeof filingActivityStatus>
): 'green' | 'amber' | 'gray' | 'unavailable' {
  if (status === 'changes') return 'amber';
  if (status === 'no_changes') return 'green';
  if (status === 'unavailable') return 'unavailable';
  return 'gray';
}

export function CompanyCard({
  item,
  onPress,
  onPressChanges,
  onPressFiling,
  onRemove,
  stock,
  priceLoading = false,
  watchlistMode = false,
}: Props) {
  const isFetching =
    item.data_status === 'fetching' ||
    item.data_status === 'pending' ||
    item.build_status === 'building';
  const isLoading = isFetching || priceLoading;
  const status = filingActivityStatus(
    item.last_filing_date,
    item.build_status,
    item.material_changes_detected ?? false,
    item.data_status
  );
  const borderColor =
    item.material_changes_detected ? colors.accentAmber : colors.accentGreen;
  const pulseDot = status === 'changes';

  const onDotPress = () => {
    if (status === 'changes' && onPressChanges) onPressChanges();
    else if (status === 'no_changes' && onPressFiling) onPressFiling();
  };

  return (
    <View style={styles.cardOuter}>
      <PressableScale style={[styles.card, { borderLeftColor: borderColor }]} onPress={onPress}>
        <PressableScale
          style={styles.dotSlot}
          onPress={onDotPress}
          disabled={!onPressChanges && !onPressFiling}
          scaleTo={0.92}
        >
          <GlowingDot variant={dotVariant(status)} pulse={pulseDot} size={10} />
        </PressableScale>

        {onRemove ? (
          <PressableScale style={styles.removeBtn} onPress={onRemove} scaleTo={0.9}>
            <X size={14} color={colors.textSecondary} />
          </PressableScale>
        ) : null}

        <View style={[styles.body, onRemove && styles.bodyWithRemove]}>
          <View style={styles.topRow}>
            <View style={styles.left}>
              <Text style={styles.ticker}>{item.ticker}</Text>
              <Text style={styles.name} numberOfLines={1}>
                {item.company_name ?? '—'}
              </Text>
              {item.conviction_level && item.conviction_level > 0 ? (
                <View style={styles.convictionRow}>
                  {[1, 2, 3, 4, 5].map((level) => (
                    <View
                      key={level}
                      style={[
                        styles.convictionDot,
                        level <= item.conviction_level!
                          ? styles.convictionDotFilled
                          : styles.convictionDotEmpty,
                      ]}
                    />
                  ))}
                </View>
              ) : null}
            </View>
            <View style={styles.priceCol}>
              {watchlistMode ? null : isLoading ? (
                <>
                  <Shimmer style={styles.shimmerPrice} borderRadius={6} />
                  <Shimmer style={styles.shimmerChange} borderRadius={4} />
                </>
              ) : stock ? (
                <>
                  <AnimatedNumber
                    value={stock.price}
                    formatter={(n) => `$${n.toFixed(2)}`}
                    style={styles.price}
                  />
                  <View style={styles.changeRow}>
                    {stock.isUp ? (
                      <TrendingUp size={13} color={colors.success} />
                    ) : (
                      <TrendingDown size={13} color={colors.danger} />
                    )}
                    <AnimatedNumber
                      value={Math.abs(stock.changePercent)}
                      formatter={(n) => `${stock.isUp ? '+' : '-'}${n.toFixed(1)}%`}
                      style={{
                        fontSize: 13,
                        fontWeight: '600',
                        color: stock.isUp ? colors.success : colors.danger,
                      }}
                    />
                  </View>
                </>
              ) : (
                <Text style={styles.price}>—</Text>
              )}
            </View>
          </View>

          {item.material_changes_detected && item.change_summary ? (
            <Text style={styles.changePreview} numberOfLines={2}>
              {item.change_summary}
            </Text>
          ) : null}
        </View>
      </PressableScale>
    </View>
  );
}

const styles = StyleSheet.create({
  cardOuter: {
    marginBottom: spacing.sm,
  },
  card: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    borderLeftWidth: 3,
    padding: spacing.base,
    paddingTop: spacing.lg,
    position: 'relative',
  },
  dotSlot: {
    position: 'absolute',
    top: spacing.sm,
    right: spacing.sm,
    zIndex: 2,
  },
  removeBtn: {
    position: 'absolute',
    top: spacing.sm,
    left: spacing.sm,
    zIndex: 2,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: colors.background,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: colors.border,
  },
  body: {
    paddingRight: spacing.xl,
  },
  bodyWithRemove: {
    paddingLeft: spacing.xl,
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
  },
  left: { flex: 1, minWidth: 0, paddingRight: spacing.sm },
  ticker: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.textPrimary,
    letterSpacing: -0.2,
  },
  name: {
    fontSize: 13,
    fontWeight: '300',
    color: colors.textSecondary,
    marginTop: 2,
  },
  convictionRow: {
    flexDirection: 'row',
    gap: 4,
    marginTop: 6,
  },
  convictionDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
  },
  convictionDotFilled: {
    backgroundColor: colors.accentAmber,
  },
  convictionDotEmpty: {
    backgroundColor: colors.border,
  },
  priceCol: {
    alignItems: 'flex-end',
    minWidth: 88,
    minHeight: 44,
    justifyContent: 'center',
  },
  shimmerPrice: {
    width: 72,
    height: 20,
    marginBottom: 6,
  },
  shimmerChange: {
    width: 48,
    height: 14,
  },
  price: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  changeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    marginTop: 2,
  },
  change: {
    fontSize: 13,
    fontWeight: '600',
  },
  changePreview: {
    fontSize: 13,
    fontWeight: '400',
    color: colors.accentAmber,
    marginTop: spacing.sm,
    lineHeight: 18,
  },
});
