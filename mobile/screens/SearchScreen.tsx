import React, { useCallback, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useFocusEffect } from '@react-navigation/native';

import { portfolio } from '../api/client';
import type { MonitoredCompany } from '../api/types';
import { COLORS } from '../config';
import { useTrial } from '../context/TrialContext';
import type { SearchStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<SearchStackParamList, 'SearchMain'>;

export function SearchScreen({ navigation }: Props) {
  const { requireTrial } = useTrial();
  const [query, setQuery] = useState('');
  const [monitored, setMonitored] = useState<MonitoredCompany[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMonitored(await portfolio.companies());
    } catch {
      setMonitored([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  const monitoredSet = useMemo(
    () => new Set(monitored.map((c) => c.ticker.toUpperCase())),
    [monitored]
  );

  const results = useMemo(() => {
    const q = query.trim().toUpperCase();
    if (!q) return monitored;
    return monitored.filter(
      (c) =>
        c.ticker.includes(q) ||
        (c.company_name ?? '').toUpperCase().includes(q)
    );
  }, [query, monitored]);

  const performAddTicker = async (ticker: string) => {
    setAdding(ticker);
    try {
      const res = await portfolio.addCompany(ticker);
      await load();
      if (res.status === 'ready') {
        Alert.alert('Added', `${ticker} is ready to monitor`);
      } else {
        Alert.alert(
          'Building',
          `${ticker} is being built (~${res.estimated_minutes ?? 30} min). You'll get a notification when ready.`
        );
      }
    } catch {
      Alert.alert('Error', `Could not add ${ticker}`);
    } finally {
      setAdding(null);
    }
  };

  const addTicker = (ticker: string) => {
    if (!requireTrial(() => void performAddTicker(ticker))) return;
  };

  const onSubmitSearch = () => {
    const ticker = query.trim().toUpperCase();
    if (!ticker) return;
    if (monitoredSet.has(ticker)) {
      navigation.navigate('CompanyProfile', { ticker });
      return;
    }
    addTicker(ticker);
  };

  const renderItem = ({ item }: { item: MonitoredCompany }) => {
    const isMonitored = monitoredSet.has(item.ticker);
    return (
      <TouchableOpacity
        style={styles.row}
        onPress={() => {
          if (isMonitored) {
            navigation.navigate('CompanyProfile', { ticker: item.ticker });
          } else {
            addTicker(item.ticker);
          }
        }}
        disabled={adding === item.ticker}
      >
        <View>
          <Text style={styles.ticker}>{item.ticker}</Text>
          <Text style={styles.name}>{item.company_name ?? '—'}</Text>
        </View>
        {adding === item.ticker ? (
          <ActivityIndicator color={COLORS.primary} />
        ) : isMonitored ? (
          <Text style={styles.chevron}>›</Text>
        ) : (
          <Text style={styles.badge}>Tap to add</Text>
        )}
      </TouchableOpacity>
    );
  };

  return (
    <View style={styles.container}>
      <TextInput
        style={styles.search}
        placeholder="Search ticker or company…"
        value={query}
        onChangeText={setQuery}
        onSubmitEditing={onSubmitSearch}
        autoCapitalize="characters"
        returnKeyType="search"
      />
      {query.trim() && !results.some((r) => r.ticker === query.trim().toUpperCase()) && (
        <TouchableOpacity style={styles.addRow} onPress={onSubmitSearch}>
          <Text style={styles.addRowText}>Add {query.trim().toUpperCase()} to portfolio</Text>
        </TouchableOpacity>
      )}
      {loading ? (
        <ActivityIndicator style={{ marginTop: 24 }} color={COLORS.primary} />
      ) : (
        <FlatList
          data={results}
          keyExtractor={(item) => item.ticker}
          renderItem={renderItem}
          ListEmptyComponent={
            <Text style={styles.empty}>
              {query ? 'No matches in your portfolio. Tap above to add a new ticker.' : 'Search or add a ticker above'}
            </Text>
          }
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 12 },
  search: {
    backgroundColor: COLORS.white,
    borderRadius: 10,
    padding: 14,
    fontSize: 16,
    marginBottom: 8,
  },
  addRow: {
    backgroundColor: COLORS.primary,
    padding: 12,
    borderRadius: 10,
    marginBottom: 8,
    alignItems: 'center',
  },
  addRowText: { color: COLORS.white, fontWeight: '600' },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: COLORS.white,
    padding: 14,
    borderRadius: 10,
    marginBottom: 8,
  },
  ticker: { fontSize: 17, fontWeight: '700' },
  name: { color: COLORS.gray600, marginTop: 2 },
  badge: { color: COLORS.primary, fontWeight: '600', fontSize: 13 },
  chevron: { fontSize: 28, color: COLORS.gray600, fontWeight: '300' },
  empty: { textAlign: 'center', color: COLORS.gray600, marginTop: 24, paddingHorizontal: 20 },
});
