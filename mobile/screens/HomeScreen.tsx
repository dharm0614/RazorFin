import React, { useCallback, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Modal,
  RefreshControl,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useBottomTabBarHeight } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';

import { portfolio } from '../api/client';
import type { Holding } from '../api/types';
import { CompanyCard } from '../components/CompanyCard';
import { PlaidConnectBanner } from '../components/PlaidConnectBanner';
import { PlaidSecurityNote } from '../components/PlaidSecurityNote';
import { PortfolioChatBar } from '../components/PortfolioChatBar';
import { COLORS } from '../config';
import { useAuth } from '../context/AuthContext';
import { usePlaidLink } from '../hooks/usePlaidLink';
import { useLiveStockPrices } from '../hooks/useLiveStockPrices';
import type { HomeStackParamList } from '../navigation/types';
import { displayFirstName, timeOfDayGreeting } from '../utils/format';

type Props = NativeStackScreenProps<HomeStackParamList, 'HomeMain'>;

const CHAT_BAR_EXTRA = 64;

export function HomeScreen({ navigation }: Props) {
  const tabBarHeight = useBottomTabBarHeight();
  const { user, userProfile, isPlaidConnected, refreshUser } = useAuth();
  const { openPlaidLink, linking: plaidLinking } = usePlaidLink();
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [modalVisible, setModalVisible] = useState(false);
  const [newTicker, setNewTicker] = useState('');
  const [adding, setAdding] = useState(false);
  const [inlineTicker, setInlineTicker] = useState('');
  const [inlineAdding, setInlineAdding] = useState(false);

  const tickers = useMemo(() => holdings.map((h) => h.ticker), [holdings]);
  const { prices, loading: pricesLoading, refresh: refreshPrices } = useLiveStockPrices(tickers);

  const load = useCallback(async () => {
    try {
      const data = await portfolio.holdings();
      setHoldings(data);
    } catch {
      setHoldings([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      load();
    }, [load])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    await refreshPrices();
  };

  const plan = userProfile?.plan_type ?? user?.plan_type;
  const maxCompanies = plan === 'platinum' ? 999 : 15;
  const canAdd = holdings.length < maxCompanies;

  const firstName = displayFirstName(user?.first_name, user?.email ?? '');

  const addCompany = async (tickerRaw: string, fromInline = false) => {
    const ticker = tickerRaw.trim().toUpperCase();
    if (!ticker) return;
    if (fromInline) {
      setInlineAdding(true);
    } else {
      setAdding(true);
    }
    try {
      const res = await portfolio.addCompany(ticker);
      setModalVisible(false);
      setNewTicker('');
      setInlineTicker('');
      await load();
      if (res.status === 'building') {
        alert(`Building ${ticker} — ready in ~${res.estimated_minutes ?? 30} min`);
      }
    } catch {
      alert('Could not add company');
    } finally {
      setAdding(false);
      setInlineAdding(false);
    }
  };

  const onConnectPlaid = async () => {
    const ok = await openPlaidLink();
    if (ok) {
      await refreshUser();
      await load();
    }
  };

  const openChat = () => {
    const ticker = holdings[0]?.ticker ?? 'AAPL';
    navigation.navigate('Chat', { ticker, autoFocus: true });
  };

  const listBottomPadding = tabBarHeight + CHAT_BAR_EXTRA + 16;

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  const showPlaidBanner = !isPlaidConnected;
  const showPlaidEmptyState = !isPlaidConnected && holdings.length === 0;

  return (
    <View style={styles.container}>
      <Text style={styles.greeting}>
        {timeOfDayGreeting()}, {firstName}
      </Text>
      {showPlaidBanner && (
        <PlaidConnectBanner onPress={onConnectPlaid} loading={plaidLinking} />
      )}
      {showPlaidEmptyState ? (
        <View style={styles.plaidEmpty}>
          <View style={styles.plaidIconWrap}>
            <Ionicons name="briefcase-outline" size={56} color={COLORS.splash} />
          </View>
          <Text style={styles.plaidEmptyTitle}>Your portfolio is one tap away</Text>
          <Text style={styles.plaidEmptyText}>
            Connect your brokerage to see holdings, health scores, and filing alerts tailored
            to what you own.
          </Text>
          <TouchableOpacity
            style={styles.plaidPrimaryBtn}
            onPress={onConnectPlaid}
            disabled={plaidLinking}
          >
            {plaidLinking ? (
              <ActivityIndicator color={COLORS.white} />
            ) : (
              <Text style={styles.plaidPrimaryBtnText}>Connect Your Brokerage Account</Text>
            )}
          </TouchableOpacity>
          <Text style={styles.manualLabel}>Or add a company by ticker</Text>
          <View style={styles.inlineSearchRow}>
            <TextInput
              style={styles.inlineInput}
              placeholder="e.g. AAPL"
              placeholderTextColor={COLORS.gray600}
              autoCapitalize="characters"
              value={inlineTicker}
              onChangeText={setInlineTicker}
              onSubmitEditing={() => addCompany(inlineTicker, true)}
            />
            <TouchableOpacity
              style={styles.inlineAddBtn}
              onPress={() => addCompany(inlineTicker, true)}
              disabled={inlineAdding}
            >
              {inlineAdding ? (
                <ActivityIndicator color={COLORS.white} size="small" />
              ) : (
                <Text style={styles.inlineAddText}>Add</Text>
              )}
            </TouchableOpacity>
          </View>
          <PlaidSecurityNote />
        </View>
      ) : holdings.length === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.emptyTitle}>No companies yet</Text>
          <Text style={styles.emptyText}>Add companies to track filings and alerts.</Text>
          <TouchableOpacity style={styles.addBtn} onPress={() => setModalVisible(true)}>
            <Text style={styles.addBtnText}>Add Companies</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <FlatList
          data={holdings}
          keyExtractor={(item) => item.ticker}
          renderItem={({ item }) => (
            <CompanyCard
              item={{
                ticker: item.ticker,
                company_name: item.company_name,
                health_score: item.health_score,
                build_status: item.build_status,
              }}
              stock={prices[item.ticker.toUpperCase()]}
              priceLoading={pricesLoading && !prices[item.ticker.toUpperCase()]}
              onPress={() =>
                navigation.navigate('CompanyProfile', { ticker: item.ticker })
              }
            />
          )}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
          contentContainerStyle={{ paddingBottom: listBottomPadding }}
          showsVerticalScrollIndicator={false}
        />
      )}
      {canAdd && holdings.length > 0 && (
        <TouchableOpacity
          style={[styles.addFab, { bottom: tabBarHeight + CHAT_BAR_EXTRA + 8 }]}
          onPress={() => setModalVisible(true)}
        >
          <Ionicons name="add" size={22} color={COLORS.white} />
        </TouchableOpacity>
      )}
      {!showPlaidEmptyState && (
        <PortfolioChatBar bottomOffset={tabBarHeight} onPress={openChat} onSendPress={openChat} />
      )}
      <Modal visible={modalVisible} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modal}>
            <Text style={styles.modalTitle}>Add Company</Text>
            <TextInput
              style={styles.input}
              placeholder="Ticker (e.g. AAPL)"
              autoCapitalize="characters"
              value={newTicker}
              onChangeText={setNewTicker}
            />
            <TouchableOpacity
              style={styles.addBtn}
              onPress={() => addCompany(newTicker)}
              disabled={adding}
            >
              {adding ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <Text style={styles.addBtnText}>Add</Text>
              )}
            </TouchableOpacity>
            <TouchableOpacity onPress={() => setModalVisible(false)}>
              <Text style={styles.cancel}>Cancel</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.gray100, padding: 16 },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  greeting: { fontSize: 22, fontWeight: '700', color: COLORS.text, marginBottom: 12 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32 },
  emptyTitle: { fontSize: 20, fontWeight: '700' },
  emptyText: { textAlign: 'center', color: COLORS.gray600, marginTop: 8, marginBottom: 20 },
  plaidEmpty: { flex: 1, paddingHorizontal: 8, paddingTop: 8 },
  plaidIconWrap: {
    alignSelf: 'center',
    width: 96,
    height: 96,
    borderRadius: 48,
    backgroundColor: '#e8f3ed',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 20,
  },
  plaidEmptyTitle: {
    fontSize: 22,
    fontWeight: '800',
    textAlign: 'center',
    color: COLORS.text,
    marginBottom: 10,
  },
  plaidEmptyText: {
    fontSize: 15,
    lineHeight: 22,
    textAlign: 'center',
    color: COLORS.gray600,
    marginBottom: 24,
  },
  plaidPrimaryBtn: {
    backgroundColor: COLORS.splash,
    height: 54,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 24,
  },
  plaidPrimaryBtnText: { color: COLORS.white, fontSize: 17, fontWeight: '700' },
  manualLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: COLORS.gray600,
    textAlign: 'center',
    marginBottom: 10,
  },
  inlineSearchRow: { flexDirection: 'row', gap: 8, marginBottom: 8 },
  inlineInput: {
    flex: 1,
    borderWidth: 1,
    borderColor: COLORS.gray200,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 16,
    backgroundColor: COLORS.white,
  },
  inlineAddBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingHorizontal: 20,
    justifyContent: 'center',
    alignItems: 'center',
  },
  inlineAddText: { color: COLORS.white, fontWeight: '700', fontSize: 15 },
  addBtn: { backgroundColor: COLORS.primary, paddingHorizontal: 24, paddingVertical: 14, borderRadius: 10 },
  addBtnText: { color: COLORS.white, fontWeight: '700' },
  addFab: {
    position: 'absolute',
    left: 20,
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: COLORS.primaryDark,
    alignItems: 'center',
    justifyContent: 'center',
  },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'flex-end' },
  modal: { backgroundColor: COLORS.white, padding: 24, borderTopLeftRadius: 16, borderTopRightRadius: 16 },
  modalTitle: { fontSize: 20, fontWeight: '700', marginBottom: 12 },
  input: { borderWidth: 1, borderColor: COLORS.gray200, borderRadius: 10, padding: 14, marginBottom: 12 },
  cancel: { textAlign: 'center', color: COLORS.gray600, marginTop: 12 },
});
