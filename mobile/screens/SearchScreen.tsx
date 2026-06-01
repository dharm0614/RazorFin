import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';

import { companies } from '../api/client';
import type { CompanySearchResult } from '../api/types';
import { COLORS } from '../config';
import type { SearchStackParamList } from '../navigation/types';

const SEARCH_BORDER = '#E5E7EB';
const SEARCH_BG = '#F9FAFB';
const SEARCH_PLACEHOLDER = '#9CA3AF';
const SEARCH_ICON = '#374151';
const DEBOUNCE_MS = 300;

type Props = NativeStackScreenProps<SearchStackParamList, 'SearchMain'>;

export function SearchScreen({ navigation }: Props) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<CompanySearchResult[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      setSearching(false);
      return;
    }

    setSearching(true);
    const timer = setTimeout(() => {
      void (async () => {
        try {
          setResults(await companies.search(trimmed));
        } catch {
          setResults([]);
        } finally {
          setSearching(false);
        }
      })();
    }, DEBOUNCE_MS);

    return () => clearTimeout(timer);
  }, [query]);

  const renderItem = ({ item }: { item: CompanySearchResult }) => (
    <TouchableOpacity
      style={styles.row}
      onPress={() => navigation.navigate('CompanyProfile', { ticker: item.ticker })}
    >
      <View style={styles.rowText}>
        <Text style={styles.ticker}>{item.ticker}</Text>
        <Text style={styles.name} numberOfLines={2}>
          {item.company_name ?? '—'}
        </Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={COLORS.gray600} />
    </TouchableOpacity>
  );

  const trimmed = query.trim();
  const showEmpty = trimmed.length > 0 && !searching && results.length === 0;

  return (
    <View style={styles.container}>
      <View style={styles.searchWrap}>
        <Ionicons name="search" size={20} color={SEARCH_ICON} style={styles.searchIcon} />
        <TextInput
          style={styles.search}
          placeholder="Search ticker or company"
          placeholderTextColor={SEARCH_PLACEHOLDER}
          value={query}
          onChangeText={setQuery}
          autoCapitalize="characters"
          autoCorrect={false}
          clearButtonMode="while-editing"
        />
      </View>

      {!trimmed ? (
        <Text style={styles.hint}>Search all 10,000+ public companies by ticker or name.</Text>
      ) : searching ? (
        <ActivityIndicator style={styles.loader} color={COLORS.primary} />
      ) : showEmpty ? (
        <Text style={styles.empty}>No companies match “{trimmed}”.</Text>
      ) : (
        <FlatList
          data={results}
          keyExtractor={(item) => item.ticker}
          renderItem={renderItem}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={styles.listContent}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 12 },
  searchWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: SEARCH_BG,
    borderWidth: 1,
    borderColor: SEARCH_BORDER,
    borderRadius: 8,
    marginBottom: 8,
    paddingHorizontal: 12,
  },
  searchIcon: {
    marginRight: 8,
  },
  search: {
    flex: 1,
    paddingVertical: 12,
    fontSize: 16,
    color: COLORS.text,
  },
  hint: {
    textAlign: 'center',
    color: COLORS.gray600,
    marginTop: 24,
    paddingHorizontal: 20,
    lineHeight: 22,
  },
  loader: { marginTop: 24 },
  listContent: { paddingBottom: 24 },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: COLORS.white,
    padding: 14,
    borderRadius: 10,
    marginBottom: 8,
  },
  rowText: { flex: 1, minWidth: 0, marginRight: 8 },
  ticker: { fontSize: 17, fontWeight: '700', color: COLORS.text },
  name: { color: COLORS.gray600, marginTop: 4, fontSize: 14 },
  empty: { textAlign: 'center', color: COLORS.gray600, marginTop: 24, paddingHorizontal: 20 },
});
