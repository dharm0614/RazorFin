import React, { useCallback, useEffect, useState } from 'react';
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
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';

import { companies, portfolio } from '../api/client';
import type { CompanySearchResult, Holding } from '../api/types';
import { COLORS } from '../config';
import { LIGHT_PLACEHOLDER, LIGHT_TEXT_INPUT } from '../constants/textInput';
import { PressableScale } from '../components/ui/PressableScale';
import { useTrial } from '../context/TrialContext';
import type { SearchStackParamList } from '../navigation/types';
import { portfolioEvents } from '../utils/portfolioEvents';

const SEARCH_BORDER = '#E5E7EB';
const SEARCH_BG = '#F9FAFB';
const SEARCH_ICON = '#374151';
const DEBOUNCE_MS = 300;

type Props = NativeStackScreenProps<SearchStackParamList, 'SearchMain'>;

export function SearchScreen({ navigation }: Props) {
  const { requireTrial } = useTrial();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<CompanySearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [portfolioTickers, setPortfolioTickers] = useState<Set<string>>(new Set());
  const [addingTicker, setAddingTicker] = useState<string | null>(null);

  const loadPortfolio = useCallback(async () => {
    try {
      const holdings = await portfolio.holdings();
      setPortfolioTickers(new Set(holdings.map((h) => h.ticker.toUpperCase())));
    } catch {
      setPortfolioTickers(new Set());
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      void loadPortfolio();
    }, [loadPortfolio])
  );

  useEffect(() => {
    const unsub = portfolioEvents.onAdded(() => {
      void loadPortfolio();
    });
    return () => {
      unsub();
    };
  }, [loadPortfolio]);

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

  const addToPortfolio = (item: CompanySearchResult) => {
    const ticker = item.ticker.toUpperCase();
    if (portfolioTickers.has(ticker)) return;

    if (
      !requireTrial(() => {
        void doAdd(ticker, item.company_name);
      })
    ) {
      return;
    }
  };

  const doAdd = async (ticker: string, companyName: string | null) => {
    setAddingTicker(ticker);
    const optimistic: Holding = {
      ticker,
      company_name: companyName,
      quantity: 0,
      market_value: 0,
      last_updated: new Date().toISOString(),
      last_filing_date: null,
      last_filing_type: null,
      material_changes_detected: false,
      unread_changes: false,
      latest_filing_alert_id: null,
      latest_filing_id: null,
      unread_alert_count: 0,
      build_status: 'building',
      data_status: 'fetching',
    };
    setPortfolioTickers((prev) => new Set([...prev, ticker]));
    portfolioEvents.emitAdded(optimistic);

    try {
      await portfolio.addHolding(ticker);
    } catch {
      setPortfolioTickers((prev) => {
        const next = new Set(prev);
        next.delete(ticker);
        return next;
      });
      Alert.alert('Error', `Could not add ${ticker} to your portfolio.`);
    } finally {
      setAddingTicker(null);
    }
  };

  const renderItem = ({ item }: { item: CompanySearchResult }) => {
    const inPortfolio = portfolioTickers.has(item.ticker.toUpperCase());
    const isAdding = addingTicker === item.ticker.toUpperCase();

    return (
      <View style={styles.row}>
        <View style={styles.rowText}>
          <Text style={styles.ticker}>{item.ticker}</Text>
          <Text style={styles.name} numberOfLines={2}>
            {item.company_name ?? '—'}
          </Text>
        </View>
        <View style={styles.actions}>
          {inPortfolio ? (
            <View style={styles.checkWrap}>
              <Ionicons name="checkmark-circle" size={28} color={COLORS.green} />
            </View>
          ) : (
            <PressableScale
              style={styles.addBtn}
              onPress={() => addToPortfolio(item)}
              disabled={isAdding}
            >
              {isAdding ? (
                <ActivityIndicator size="small" color={COLORS.white} />
              ) : (
                <Ionicons name="add" size={22} color={COLORS.white} />
              )}
            </PressableScale>
          )}
          <PressableScale
            style={styles.viewBtn}
            onPress={() =>
              navigation.navigate('CompanyProfile', {
                ticker: item.ticker,
                fromScreen: 'search',
              })
            }
          >
            <Ionicons name="chevron-forward" size={20} color={COLORS.gray600} />
          </PressableScale>
        </View>
      </View>
    );
  };

  const trimmed = query.trim();
  const showEmpty = trimmed.length > 0 && !searching && results.length === 0;

  return (
    <View style={styles.container}>
      <View style={styles.searchWrap}>
        <Ionicons name="search" size={20} color={SEARCH_ICON} style={styles.searchIcon} />
        <TextInput
          style={styles.search}
          placeholder="Search ticker or company"
          placeholderTextColor={LIGHT_PLACEHOLDER}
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
  searchIcon: { marginRight: 8 },
  search: {
    flex: 1,
    paddingVertical: 12,
    fontSize: 16,
    ...LIGHT_TEXT_INPUT,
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
    alignItems: 'center',
    backgroundColor: COLORS.white,
    padding: 14,
    borderRadius: 10,
    marginBottom: 8,
  },
  rowText: { flex: 1, minWidth: 0, marginRight: 8 },
  ticker: { fontSize: 17, fontWeight: '700', color: COLORS.text },
  name: { color: COLORS.gray600, marginTop: 4, fontSize: 14 },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  portfolioBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  portfolioBtnAdd: { backgroundColor: '#00D26A' },
  portfolioBtnIn: { backgroundColor: '#0D2B1A' },
  viewBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: COLORS.gray200,
    alignItems: 'center',
    justifyContent: 'center',
  },
  empty: { textAlign: 'center', color: COLORS.gray600, marginTop: 24, paddingHorizontal: 20 },
});
