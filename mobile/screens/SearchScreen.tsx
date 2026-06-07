import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Keyboard,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';

import { companies, portfolio, watchlist as watchlistApi } from '../api/client';
import { navigationRef } from '../navigation/navigationRef';
import type { CompanySearchResult, Holding } from '../api/types';
import { DARK_PLACEHOLDER, DARK_TEXT_INPUT } from '../constants/textInput';
import { colors, radius, spacing, typography } from '../constants/theme';
import { PressableScale } from '../components/ui/PressableScale';
import { useTrial } from '../context/TrialContext';
import type { SearchStackParamList } from '../navigation/types';
import { portfolioEvents } from '../utils/portfolioEvents';

const DEBOUNCE_MS = 300;

type Props = NativeStackScreenProps<SearchStackParamList, 'SearchMain'>;

export function SearchScreen({ navigation }: Props) {
  const { requireTrial } = useTrial();
  const searchInputRef = useRef<TextInput>(null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<CompanySearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [portfolioTickers, setPortfolioTickers] = useState<Set<string>>(new Set());
  const [watchlistTickers, setWatchlistTickers] = useState<Set<string>>(new Set());
  const [addingTicker, setAddingTicker] = useState<string | null>(null);
  const [togglingWatchlist, setTogglingWatchlist] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [holdings, watchlistItems] = await Promise.all([
        portfolio.holdings(),
        watchlistApi.list().catch(() => []),
      ]);
      setPortfolioTickers(new Set(holdings.map((h) => h.ticker.toUpperCase())));
      setWatchlistTickers(new Set(watchlistItems.map((w) => w.ticker.toUpperCase())));
    } catch {
      setPortfolioTickers(new Set());
      setWatchlistTickers(new Set());
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      void loadData();
    }, [loadData])
  );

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
    setPortfolioTickers((prev) => {
      const next = new Set(prev);
      next.add(ticker);
      return next;
    });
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

  const handleWatchlistToggle = async (tickerRaw: string) => {
    const ticker = tickerRaw.toUpperCase();
    const isOnWatchlist = watchlistTickers.has(ticker);
    setTogglingWatchlist(ticker);

    if (isOnWatchlist) {
      setWatchlistTickers((prev) => {
        const next = new Set(prev);
        next.delete(ticker);
        return next;
      });
      try {
        await watchlistApi.remove(ticker);
      } catch {
        setWatchlistTickers((prev) => new Set(prev).add(ticker));
      }
    } else {
      setWatchlistTickers((prev) => new Set(prev).add(ticker));
      try {
        await watchlistApi.add(ticker);
      } catch {
        setWatchlistTickers((prev) => {
          const next = new Set(prev);
          next.delete(ticker);
          return next;
        });
      }
    }
    setTogglingWatchlist(null);
  };

  const dismissKeyboard = useCallback(() => {
    searchInputRef.current?.blur();
    Keyboard.dismiss();
  }, []);

  const renderItem = ({ item }: { item: CompanySearchResult }) => {
    const ticker = item.ticker.toUpperCase();
    const isInPortfolio = portfolioTickers.has(ticker);
    const isOnWatchlist = watchlistTickers.has(ticker);
    const isAdding = addingTicker === ticker;
    const isTogglingWatchlist = togglingWatchlist === ticker;

    const openProfile = () => {
      dismissKeyboard();
      navigation.navigate('CompanyProfile', {
        ticker: item.ticker,
        fromScreen: 'search',
      });
    };

    return (
      <View style={styles.row}>
        <PressableScale style={styles.rowMain} onPress={openProfile}>
          <View style={styles.rowText}>
            <Text style={styles.ticker}>{item.ticker}</Text>
            <Text style={styles.name} numberOfLines={2}>
              {item.company_name ?? '—'}
            </Text>
          </View>
          <TouchableOpacity
            onPress={() => void handleWatchlistToggle(ticker)}
            disabled={isTogglingWatchlist}
            activeOpacity={0.7}
            style={styles.bookmarkBtn}
          >
            {isTogglingWatchlist ? (
              <ActivityIndicator size="small" color="#FFB800" />
            ) : (
              <Ionicons
                name={isOnWatchlist ? 'bookmark' : 'bookmark-outline'}
                size={18}
                color={isOnWatchlist ? '#FFB800' : '#4B5563'}
              />
            )}
          </TouchableOpacity>
        </PressableScale>
        <View style={styles.actions}>
          <TouchableOpacity
            onPress={() => {
              dismissKeyboard();
              navigationRef.navigate('Compare', { initialTickers: [ticker] });
            }}
            activeOpacity={0.75}
            style={styles.compareBtn}
          >
            <Ionicons name="git-compare-outline" size={18} color={colors.accentGreen} />
          </TouchableOpacity>
          <TouchableOpacity
            onPress={() => !isInPortfolio && addToPortfolio(item)}
            disabled={isInPortfolio || isAdding}
            activeOpacity={0.75}
            style={[
              styles.portfolioBtn,
              isInPortfolio ? styles.portfolioBtnIn : styles.portfolioBtnAdd,
            ]}
          >
            {isAdding ? (
              <ActivityIndicator size="small" color="#000000" />
            ) : (
              <Ionicons
                name={isInPortfolio ? 'checkmark' : 'add'}
                size={18}
                color={isInPortfolio ? colors.accentGreen : '#000000'}
              />
            )}
          </TouchableOpacity>
          <PressableScale style={styles.viewBtn} onPress={openProfile}>
            <Ionicons name="chevron-forward" size={20} color={colors.textSecondary} />
          </PressableScale>
        </View>
      </View>
    );
  };

  const trimmed = query.trim();
  const showEmpty = trimmed.length > 0 && !searching && results.length === 0;

  return (
    <Pressable style={styles.container} onPress={dismissKeyboard}>
      <View style={styles.searchWrap}>
        <Ionicons name="search" size={20} color={colors.textSecondary} style={styles.searchIcon} />
        <TextInput
          ref={searchInputRef}
          style={styles.search}
          placeholder="Search ticker or company"
          placeholderTextColor={DARK_PLACEHOLDER}
          value={query}
          onChangeText={setQuery}
          autoCapitalize="characters"
          autoCorrect={false}
          clearButtonMode="while-editing"
        />
      </View>

      {!trimmed ? (
        <Text style={styles.hint}>
          Search all 10,000+ public companies by ticker or name.
        </Text>
      ) : searching ? (
        <ActivityIndicator style={styles.loader} color={colors.accentGreen} />
      ) : showEmpty ? (
        <Text style={styles.empty}>No companies match “{trimmed}”.</Text>
      ) : (
        <FlatList
          data={results}
          keyExtractor={(item) => item.ticker}
          extraData={{ portfolioTickers, watchlistTickers }}
          renderItem={renderItem}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          onScrollBeginDrag={dismissKeyboard}
          contentContainerStyle={styles.listContent}
        />
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background, padding: spacing.md },
  searchWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    marginBottom: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  searchIcon: { marginRight: spacing.sm },
  search: {
    flex: 1,
    paddingVertical: 12,
    fontSize: 16,
    ...DARK_TEXT_INPUT,
  },
  hint: {
    textAlign: 'center',
    color: colors.textSecondary,
    marginTop: spacing.xl,
    paddingHorizontal: spacing.lg,
    lineHeight: 22,
    ...typography.body,
  },
  loader: { marginTop: spacing.xl },
  listContent: { paddingBottom: spacing.xl },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.cardBackground,
    padding: 14,
    borderRadius: radius.md,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  rowMain: {
    flex: 1,
    minWidth: 0,
    marginRight: spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
  },
  rowText: { flex: 1, minWidth: 0 },
  ticker: { fontSize: 17, fontWeight: '700', color: colors.textPrimary },
  name: { color: colors.textSecondary, marginTop: 4, fontSize: 14 },
  bookmarkBtn: {
    width: 32,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 8,
  },
  actions: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  compareBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.inputBackground,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  portfolioBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  portfolioBtnAdd: { backgroundColor: colors.accentGreen },
  portfolioBtnIn: { backgroundColor: '#0D2B1A' },
  viewBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.inputBackground,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  empty: {
    textAlign: 'center',
    color: colors.textSecondary,
    marginTop: spacing.xl,
    paddingHorizontal: spacing.lg,
  },
});
