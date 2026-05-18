import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useFocusEffect } from '@react-navigation/native';

import { alerts } from '../api/client';
import type { AlertListItem } from '../api/types';
import { COLORS } from '../config';
import type { AlertsStackParamList } from '../navigation/types';
import { timeAgo } from '../utils/format';

type Props = NativeStackScreenProps<AlertsStackParamList, 'AlertsMain'>;
type Filter = 'all' | 'unread' | 'high';

export function AlertsScreen({ navigation }: Props) {
  const [items, setItems] = useState<AlertListItem[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<Filter>('all');

  const load = useCallback(async (pageNum: number, append: boolean) => {
    try {
      const res = await alerts.list(pageNum, 20);
      let list = res.items;
      if (filter === 'unread') list = list.filter((a) => !a.is_read);
      if (filter === 'high') {
        list = list.filter((a) =>
          (a.summary ?? '').toLowerCase().match(/going concern|investigation|weakness|litigation/)
        );
      }
      setItems((prev) => (append ? [...prev, ...list] : list));
      setTotal(res.total);
      setPage(pageNum);
    } catch {
      if (!append) setItems([]);
    } finally {
      setLoading(false);
      setLoadingMore(false);
      setRefreshing(false);
    }
  }, [filter]);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      load(1, false);
    }, [load])
  );

  const borderColor = (item: AlertListItem) => {
    const s = (item.summary ?? '').toLowerCase();
    if (s.match(/going concern|investigation|weakness/)) return COLORS.red;
    return COLORS.green;
  };

  const renderItem = ({ item }: { item: AlertListItem }) => (
    <TouchableOpacity
      style={[styles.card, !item.is_read && styles.unread, item.is_read && styles.read]}
      onPress={() =>
        navigation.navigate('AlertDetail', {
          alertId: item.id,
          ticker: item.ticker ?? undefined,
        })
      }
    >
      <View style={[styles.border, { backgroundColor: borderColor(item) }]} />
      <View style={styles.cardBody}>
        <Text style={styles.title}>
          {item.ticker} · {item.filing_type ?? 'Filing'}
        </Text>
        <Text style={styles.summary} numberOfLines={2}>
          {item.summary}
        </Text>
        <Text style={styles.time}>{timeAgo(item.delivered_at)}</Text>
      </View>
    </TouchableOpacity>
  );

  return (
    <View style={styles.container}>
      <View style={styles.tabs}>
        {(['all', 'unread', 'high'] as Filter[]).map((f) => (
          <TouchableOpacity
            key={f}
            style={[styles.tab, filter === f && styles.tabActive]}
            onPress={() => {
              setFilter(f);
              setLoading(true);
              load(1, false);
            }}
          >
            <Text style={[styles.tabText, filter === f && styles.tabTextActive]}>
              {f === 'all' ? 'All' : f === 'unread' ? 'Unread' : 'High Priority'}
            </Text>
          </TouchableOpacity>
        ))}
      </View>
      {loading ? (
        <ActivityIndicator style={{ marginTop: 40 }} color={COLORS.primary} />
      ) : items.length === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.emptyTitle}>No alerts yet</Text>
          <Text style={styles.emptyText}>
            Alerts fire when material changes are detected in your portfolio companies.
          </Text>
        </View>
      ) : (
        <FlatList
          data={items}
          keyExtractor={(item) => item.id}
          renderItem={renderItem}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => {
                setRefreshing(true);
                load(1, false);
              }}
            />
          }
          onEndReached={() => {
            if (items.length < total && !loadingMore) {
              setLoadingMore(true);
              load(page + 1, true);
            }
          }}
          onEndReachedThreshold={0.3}
          ListFooterComponent={loadingMore ? <ActivityIndicator color={COLORS.primary} /> : null}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100 },
  tabs: { flexDirection: 'row', padding: 12, gap: 8 },
  tab: { flex: 1, paddingVertical: 8, borderRadius: 8, backgroundColor: COLORS.white, alignItems: 'center' },
  tabActive: { backgroundColor: COLORS.primary },
  tabText: { fontSize: 12, fontWeight: '600', color: COLORS.gray600 },
  tabTextActive: { color: COLORS.white },
  card: { flexDirection: 'row', backgroundColor: COLORS.white, marginHorizontal: 12, marginBottom: 8, borderRadius: 10, overflow: 'hidden' },
  unread: { backgroundColor: '#f0fdf4' },
  read: { opacity: 0.85 },
  border: { width: 4 },
  cardBody: { flex: 1, padding: 12 },
  title: { fontWeight: '700', fontSize: 15 },
  summary: { marginTop: 6, color: COLORS.gray600, lineHeight: 20 },
  time: { marginTop: 8, fontSize: 12, color: COLORS.gray600 },
  empty: { padding: 32, alignItems: 'center' },
  emptyTitle: { fontSize: 18, fontWeight: '700' },
  emptyText: { textAlign: 'center', color: COLORS.gray600, marginTop: 8 },
});
