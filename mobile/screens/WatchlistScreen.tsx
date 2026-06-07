import React, { useCallback, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  RefreshControl,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { TrendingDown, TrendingUp } from 'lucide-react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { watchlist as watchlistApi } from '../api/client';
import type { WatchlistItem } from '../api/types';
import { ChatEmptyState } from '../components/chat/ChatEmptyState';
import { AnimatedNumber } from '../components/ui/AnimatedNumber';
import { PressableScale } from '../components/ui/PressableScale';
import { Shimmer } from '../components/ui/Shimmer';
import {
  WATCHLIST_CHAT_BAR_HEIGHT,
  WatchlistChatBar,
} from '../components/WatchlistChatBar';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useLiveStockPrices } from '../hooks/useLiveStockPrices';
import { useTrial } from '../context/TrialContext';
import type { WatchlistStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<WatchlistStackParamList, 'WatchlistMain'>;

export function WatchlistScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { requireTrial } = useTrial();
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const tickers = useMemo(() => items.map((i) => i.ticker), [items]);
  const { prices, loading: pricesLoading, refresh: refreshPrices } = useLiveStockPrices(tickers);

  const load = useCallback(async () => {
    try {
      const data = await watchlistApi.list();
      setItems(data);
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      void load();
    }, [load])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    await refreshPrices();
  };

  const removeFromWatchlist = async (ticker: string) => {
    const upper = ticker.toUpperCase();
    const removed = items.find((i) => i.ticker.toUpperCase() === upper);
    setItems((prev) => prev.filter((i) => i.ticker.toUpperCase() !== upper));
    try {
      await watchlistApi.remove(upper);
    } catch {
      if (removed) {
        setItems((prev) => [...prev, removed]);
      }
      Alert.alert('Error', 'Could not remove from watchlist. Please try again.');
    }
  };

  const openChat = (initialQuestion?: string) => {
    navigation.navigate('Chat', {
      ticker: 'WATCHLIST',
      autoFocus: !initialQuestion,
      contextType: 'watchlist',
      filingLabel: 'Research Watchlist',
      initialQuestion,
      autoSend: !!initialQuestion,
    });
  };

  const handleSuggestedQuestion = (question: string) => {
    if (!requireTrial(() => openChat(question))) return;
  };

  const renderCompany = ({ item }: { item: WatchlistItem }) => {
    const stock = prices[item.ticker.toUpperCase()];
    const priceLoading = pricesLoading && !stock;

    return (
      <View style={styles.companyRow}>
        <PressableScale
          style={styles.companyMain}
          onPress={() =>
            navigation.navigate('CompanyProfile', {
              ticker: item.ticker,
              fromScreen: 'watchlist',
            })
          }
        >
          <View style={styles.companyText}>
            <Text style={styles.ticker}>{item.ticker}</Text>
            <Text style={styles.name} numberOfLines={1}>
              {item.company_name ?? '—'}
            </Text>
          </View>
          <View style={styles.priceCol}>
            {priceLoading ? (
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
        </PressableScale>
        <TouchableOpacity
          onPress={() => void removeFromWatchlist(item.ticker)}
          style={styles.bookmarkBtn}
          activeOpacity={0.7}
        >
          <Ionicons name="bookmark" size={18} color="#FFB800" />
        </TouchableOpacity>
      </View>
    );
  };

  const listFooter = (
    <View style={styles.aiSection}>
      <Text style={styles.sectionLabel}>Ask AI about your watchlist</Text>
      <ChatEmptyState contextType="watchlist" onSelect={handleSuggestedQuestion} />
    </View>
  );

  const emptyState = (
    <View style={styles.emptyWrap}>
      <View style={styles.emptyIcon}>
        <Ionicons name="bookmark-outline" size={30} color="#8B8FA8" />
      </View>
      <Text style={styles.emptyTitle}>Your research list is empty</Text>
      <Text style={styles.emptySubtitle}>
        Bookmark companies you are considering investing in. Use AI to research them before
        adding to your portfolio.
      </Text>
    </View>
  );

  if (loading && items.length === 0) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <Text style={styles.screenTitle}>Watchlist</Text>
        <ActivityIndicator style={styles.loader} color={colors.accentGreen} />
      </View>
    );
  }

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <Text style={styles.screenTitle}>Watchlist</Text>

      <FlatList
        data={items}
        keyExtractor={(item) => item.ticker}
        renderItem={renderCompany}
        ListHeaderComponent={
          items.length > 0 ? <Text style={styles.sectionLabel}>My Watchlist</Text> : null
        }
        ListEmptyComponent={emptyState}
        ListFooterComponent={listFooter}
        contentContainerStyle={[
          styles.listContent,
          { paddingBottom: WATCHLIST_CHAT_BAR_HEIGHT + spacing.lg },
        ]}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            tintColor={colors.accentGreen}
            colors={[colors.accentGreen]}
          />
        }
        showsVerticalScrollIndicator={false}
      />

      <WatchlistChatBar
        onPress={() => {
          if (!requireTrial(() => openChat())) return;
        }}
        onSendPress={() => {
          if (!requireTrial(() => openChat())) return;
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  screenTitle: {
    ...typography.title,
    color: colors.textPrimary,
    fontWeight: '700',
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.sm,
  },
  loader: { marginTop: spacing['3xl'] },
  listContent: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.sm,
  },
  sectionLabel: {
    ...typography.micro,
    fontSize: 11,
    fontWeight: '600',
    color: colors.textTertiary,
    textTransform: 'uppercase',
    letterSpacing: 1.2,
    marginBottom: spacing.sm,
    marginTop: spacing.md,
  },
  companyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    marginBottom: spacing.sm,
    paddingVertical: spacing.md,
    paddingLeft: spacing.base,
    paddingRight: spacing.sm,
  },
  companyMain: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
  },
  companyText: {
    flex: 1,
    minWidth: 0,
    marginRight: spacing.sm,
  },
  ticker: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  name: {
    fontSize: 13,
    color: colors.textSecondary,
    marginTop: 2,
  },
  priceCol: {
    alignItems: 'flex-end',
    minWidth: 72,
  },
  price: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  changeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 2,
  },
  shimmerPrice: { width: 64, height: 16, marginBottom: 4 },
  shimmerChange: { width: 48, height: 12 },
  bookmarkBtn: {
    width: 32,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: spacing.xs,
  },
  emptyWrap: {
    alignItems: 'center',
    paddingTop: 60,
    paddingHorizontal: 32,
  },
  emptyIcon: {
    width: 64,
    height: 64,
    borderRadius: 32,
    backgroundColor: '#141420',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#1E1E2E',
  },
  emptyTitle: {
    color: '#FFFFFF',
    fontSize: 20,
    fontWeight: '700',
    textAlign: 'center',
    marginBottom: 12,
  },
  emptySubtitle: {
    color: '#8B8FA8',
    fontSize: 15,
    textAlign: 'center',
    lineHeight: 22,
  },
  aiSection: {
    marginTop: spacing.lg,
  },
});
