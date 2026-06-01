import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import type { StockPriceData } from '../api/stockPrices';
import { colors, radius, shadows, spacing, typography } from '../constants/theme';
import { filingActivityDotColor, filingActivityStatus } from '../utils/filingActivity';
import { PressableScale } from './ui/PressableScale';
import { FilingActivityIndicator } from './FilingActivityIndicator';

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
}

interface Props {
  item: CompanyCardData;
  onPress: () => void;
  onPressChanges?: () => void;
  onPressFiling?: () => void;
  onRemove?: () => void;
  stock?: StockPriceData | null;
  priceLoading?: boolean;
}

export function CompanyCard({
  item,
  onPress,
  onPressChanges,
  onPressFiling,
  onRemove,
  stock,
  priceLoading = false,
}: Props) {
  const isFetching =
    item.data_status === 'fetching' ||
    item.data_status === 'pending' ||
    item.build_status === 'building';
  const status = filingActivityStatus(
    item.last_filing_date,
    item.build_status,
    item.material_changes_detected ?? false,
    item.data_status
  );
  const accent = filingActivityDotColor(status);

  return (
    <View style={styles.cardOuter}>
      {onRemove ? (
        <Pressable
          style={styles.removeBtn}
          onPress={onRemove}
          hitSlop={8}
          accessibilityLabel={`Remove ${item.ticker} from portfolio`}
        >
          <Ionicons name="close" size={16} color={colors.textTertiary} />
        </Pressable>
      ) : null}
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
          {item.material_changes_detected && item.change_summary ? (
            <Text style={styles.changePreview} numberOfLines={2}>
              {item.change_summary}
              {item.last_filing_type && item.last_filing_date
                ? ` · ${item.last_filing_type} ${new Date(item.last_filing_date).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}`
                : ''}
            </Text>
          ) : null}
        </View>
        <View style={styles.center}>
          {isFetching ? (
            <Text style={styles.building}>Loading filings…</Text>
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
        <FilingActivityIndicator
          lastFilingDate={item.last_filing_date}
          lastFilingType={item.last_filing_type}
          materialChangesDetected={item.material_changes_detected ?? false}
          unreadChanges={item.unread_changes ?? false}
          buildStatus={item.build_status}
          dataStatus={item.data_status}
          onPressChanges={onPressChanges}
          onPressFiling={onPressFiling}
        />
      </PressableScale>
    </View>
  );
}

const styles = StyleSheet.create({
  cardOuter: {
    position: 'relative',
    marginBottom: spacing.sm,
  },
  removeBtn: {
    position: 'absolute',
    top: spacing.xs,
    right: spacing.xs,
    zIndex: 2,
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: colors.inputBackground,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.borderLight,
    borderLeftWidth: 3,
    padding: spacing.base,
    paddingTop: spacing.lg,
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
  changePreview: {
    ...typography.caption,
    color: colors.warning,
    marginTop: 6,
    lineHeight: 18,
    fontWeight: '500',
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
});
