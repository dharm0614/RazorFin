import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Modal,
  RefreshControl,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { Calendar, Bell, Plus, Settings } from 'lucide-react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';

import { portfolio, alerts as alertsApi } from '../api/client';
import type { AlertListItem, Holding, PortfolioPulse } from '../api/types';
import { CompanyCard } from '../components/CompanyCard';
import { HeaderLogo } from '../components/HeaderLogo';
import { NotificationsPermissionModal } from '../components/NotificationsPermissionModal';
import { PortfolioPulseCard } from '../components/PortfolioPulseCard';
import { PlaidConnectBanner } from '../components/PlaidConnectBanner';
import {
  PORTFOLIO_CHAT_BAR_HEIGHT,
  PortfolioChatBar,
} from '../components/PortfolioChatBar';
import { SpinningLogoRefresh } from '../components/ui/SpinningLogoRefresh';
import { HomeSkeleton } from '../components/ui/HomeSkeleton';
import { PressableScale } from '../components/ui/PressableScale';
import { DARK_PLACEHOLDER, DARK_TEXT_INPUT } from '../constants/textInput';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import { useTrial } from '../context/TrialContext';
import { usePlaidLink } from '../hooks/usePlaidLink';
import { useLiveStockPrices } from '../hooks/useLiveStockPrices';
import type { HomeStackParamList } from '../navigation/types';
import { displayFirstName, timeAgo, timeOfDayGreeting } from '../utils/format';
import { navigationRef } from '../navigation/navigationRef';
import { hapticMedium } from '../utils/haptics';
import { portfolioEvents } from '../utils/portfolioEvents';
import {
  isPlaidBannerDismissed,
  setPlaidBannerDismissed,
} from '../utils/plaidBannerStorage';
import {
  clearLegacyNotificationsPromptFlag,
  hasSeenNotificationsPrompt,
} from '../utils/notificationPromptStorage';
import { subscribeOnboardingCompleted } from '../utils/onboardingGate';

type Props = NativeStackScreenProps<HomeStackParamList, 'Home'>;

export function HomeScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { user, userProfile, isEmailVerified, isPlaidConnected, refreshUser } = useAuth();
  const { requireTrial } = useTrial();
  const { openPlaidLink, linking: plaidLinking } = usePlaidLink();
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [recentAlerts, setRecentAlerts] = useState<AlertListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const listRef = useRef<FlatList<Holding>>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [hasUnreadAlerts, setHasUnreadAlerts] = useState(false);
  const [pulse, setPulse] = useState<PortfolioPulse | null>(null);
  const [modalVisible, setModalVisible] = useState(false);
  const [newTicker, setNewTicker] = useState('');
  const [adding, setAdding] = useState(false);
  const [plaidBannerDismissed, setPlaidBannerDismissedState] = useState(false);
  const [showNotificationsModal, setShowNotificationsModal] = useState(false);

  const scheduleNotificationsPrompt = useCallback(() => {
    const email = user?.email;
    if (!email || !isEmailVerified) {
      return () => undefined;
    }

    let timer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    void (async () => {
      try {
        await clearLegacyNotificationsPromptFlag();
        const seen = await hasSeenNotificationsPrompt(email);
        if (cancelled || seen) {
          return;
        }
        timer = setTimeout(() => {
          if (!cancelled) {
            setShowNotificationsModal(true);
          }
        }, 1500);
      } catch {
        // ignore storage errors
      }
    })();

    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [user?.email, isEmailVerified]);

  useEffect(() => scheduleNotificationsPrompt(), [scheduleNotificationsPrompt]);

  useFocusEffect(
    useCallback(() => {
      return scheduleNotificationsPrompt();
    }, [scheduleNotificationsPrompt])
  );

  useEffect(() => {
    return subscribeOnboardingCompleted(() => {
      scheduleNotificationsPrompt();
    });
  }, [scheduleNotificationsPrompt]);

  const notificationsModal = (
    <NotificationsPermissionModal
      visible={showNotificationsModal}
      onDismiss={() => setShowNotificationsModal(false)}
      userEmail={user?.email}
    />
  );

  const displayHoldings = holdings;
  const tickers = useMemo(() => displayHoldings.map((h) => h.ticker), [displayHoldings]);
  const { prices, loading: pricesLoading, refresh: refreshPrices } = useLiveStockPrices(tickers);

  const load = useCallback(async () => {
    try {
      const [data, alertRes, pulseRes] = await Promise.all([
        portfolio.holdings(),
        alertsApi.list(1, 20).catch(() => ({ items: [] })),
        portfolio.pulse().catch(() => null),
      ]);
      setHoldings(data);
      setPulse(pulseRes);
      const portfolioTickers = new Set(data.map((h) => h.ticker.toUpperCase()));
      const portfolioAlerts = alertRes.items
        .filter((a) => a.ticker && portfolioTickers.has(a.ticker.toUpperCase()))
        .slice(0, 5);
      setRecentAlerts(portfolioAlerts);
      setHasUnreadAlerts(alertRes.items.some((a) => !a.is_read));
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

  useEffect(() => {
    const email = user?.email;
    if (!email) return;
    void isPlaidBannerDismissed(email).then(setPlaidBannerDismissedState);
  }, [user?.email]);

  useEffect(() => {
    const unsubRemove = portfolioEvents.onRemoved(() => {
      void load();
    });
    const unsubAdd = portfolioEvents.onAdded((holding) => {
      setHoldings((prev) => {
        if (prev.some((h) => h.ticker.toUpperCase() === holding.ticker.toUpperCase())) {
          return prev;
        }
        return [...prev, holding];
      });
    });
    return () => {
      unsubRemove();
      unsubAdd();
    };
  }, [load]);

  const onRefresh = async () => {
    setRefreshing(true);
    await load();
    await refreshPrices();
  };

  const plan = userProfile?.plan_type ?? user?.plan_type;
  const maxCompanies = plan === 'platinum' ? 999 : 15;
  const canAdd = holdings.length < maxCompanies;
  const firstName = displayFirstName(user?.first_name, user?.email ?? '');
  /** Extra scroll room so the last card clears the FAB; list ends above the fixed chat bar. */
  const listBottomPadding = spacing['2xl'];

  const addCompany = async (tickerRaw: string) => {
    const ticker = tickerRaw.trim().toUpperCase();
    if (!ticker) return;
    setAdding(true);
    try {
      const res = await portfolio.addCompany(ticker);
      setModalVisible(false);
      setNewTicker('');
      await load();
      if (res.status === 'building') {
        alert(`Building ${ticker} — ready in ~${res.estimated_minutes ?? 30} min`);
      }
    } catch {
      alert('Could not add company');
    } finally {
      setAdding(false);
    }
  };

  const onConnectPlaid = () => {
    void hapticMedium();
    if (
      !requireTrial(async () => {
        const ok = await openPlaidLink();
        if (ok) {
          await refreshUser();
          await load();
        }
      })
    ) {
      return;
    }
  };

  const confirmRemove = (ticker: string) => {
    Alert.alert(
      `Remove ${ticker}?`,
      `Are you sure you want to remove ${ticker} from your portfolio?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Remove',
          style: 'destructive',
          onPress: () => void removeCompany(ticker),
        },
      ]
    );
  };

  const removeCompany = async (ticker: string) => {
    const upper = ticker.toUpperCase();
    const previous = holdings;
    setHoldings((prev) => prev.filter((h) => h.ticker.toUpperCase() !== upper));
    portfolioEvents.emitRemoved(upper);

    try {
      await portfolio.removeCompany(upper);
      await refreshPrices();
    } catch {
      setHoldings(previous);
      portfolioEvents.emitAdded(
        previous.find((h) => h.ticker.toUpperCase() === upper) ?? {
          ticker: upper,
          company_name: upper,
          quantity: 0,
          market_value: 0,
          last_updated: null,
          last_filing_date: null,
          last_filing_type: null,
          material_changes_detected: false,
          unread_changes: false,
          latest_filing_alert_id: null,
          latest_filing_id: null,
          unread_alert_count: 0,
          build_status: null,
        }
      );
      Alert.alert('Error', `Could not remove ${upper} from your portfolio.`);
    }
  };

  const scrollToAlerts = () => {
    listRef.current?.scrollToEnd({ animated: true });
  };

  const openChat = () => {
    if (
      !requireTrial(() => {
        navigation.navigate('Chat', {
          ticker: 'PORTFOLIO',
          autoFocus: true,
          contextType: 'portfolio',
          filingLabel: 'Portfolio',
        });
      })
    ) {
      return;
    }
  };

  const showPlaidBanner =
    !isPlaidConnected && displayHoldings.length > 0 && !plaidBannerDismissed;
  const showEmpty = displayHoldings.length === 0 && !loading;
  const showInitialLoad = loading && displayHoldings.length === 0;
  const showPulse =
    displayHoldings.length > 0 && pulse != null && pulse.total_companies > 0;

  const greetingBlock = (
    <>
      <Text style={styles.greeting}>
        {`${timeOfDayGreeting()},`}
        <Text style={styles.greetingName}>{` ${firstName}`}</Text>
      </Text>
      <Text style={styles.greetingSub}>Your portfolio at a glance</Text>
    </>
  );

  const scrollListHeader = (
    <>
      <SpinningLogoRefresh visible={refreshing} />
      {greetingBlock}
      {showPulse ? (
        <PortfolioPulseCard
          pulse={pulse}
          onPressChanges={scrollToAlerts}
          onPressEarnings={() => navigationRef.navigate('EarningsCalendar')}
        />
      ) : null}
      {showPlaidBanner ? (
        <PlaidConnectBanner
          onPress={onConnectPlaid}
          loading={plaidLinking}
          onDismiss={() => {
            const email = user?.email;
            if (email) {
              void setPlaidBannerDismissed(email);
            }
            setPlaidBannerDismissedState(true);
          }}
        />
      ) : null}
    </>
  );

  const goToSearch = () => {
    navigation.getParent()?.navigate('Search');
  };

  const emptyPortfolioState = (
    <View style={styles.emptyState}>
      <View style={styles.emptyIconWrap}>
        <Ionicons name="briefcase-outline" size={32} color={colors.accentGreen} />
      </View>
      <Text style={styles.emptyTitle}>Add your first company</Text>
      <Text style={styles.emptySubtitle}>
        Search for any stock you own or want to monitor. RazorFin will watch every SEC filing
        and alert you when something material changes.
      </Text>
      <PressableScale style={styles.emptyPrimaryBtn} onPress={goToSearch}>
        <Ionicons name="search" size={20} color={colors.background} />
        <Text style={styles.emptyPrimaryText}>Search Companies</Text>
      </PressableScale>
      <PressableScale style={styles.emptySecondaryBtn} onPress={onConnectPlaid}>
        <Text style={styles.emptySecondaryText}>Or connect your brokerage via Plaid</Text>
      </PressableScale>
    </View>
  );

  const headerBar = (
    <View style={[styles.header, { paddingTop: insets.top + spacing.base }]}>
      <View style={styles.headerRow}>
        <HeaderLogo size={28} />
        <Text style={styles.headerBrand}>RazorFin</Text>
        <View style={{ flex: 1 }} />
        <PressableScale
          style={styles.bellBtn}
          onPress={() => navigationRef.navigate('EarningsCalendar')}
          scaleTo={0.95}
        >
          <Calendar size={20} color={colors.textPrimary} />
        </PressableScale>
        <PressableScale
          style={[styles.bellBtn, { marginLeft: spacing.sm }]}
          onPress={scrollToAlerts}
          scaleTo={0.95}
        >
          <Bell size={20} color={colors.textPrimary} />
          {hasUnreadAlerts ? <View style={styles.bellDot} /> : null}
        </PressableScale>
        <PressableScale
          style={[styles.bellBtn, { marginLeft: spacing.sm }]}
          onPress={() => navigationRef.navigate('Settings')}
          scaleTo={0.95}
        >
          <Settings size={20} color={colors.textPrimary} />
        </PressableScale>
      </View>
    </View>
  );

  if (loading && displayHoldings.length > 0) {
    return (
      <View style={styles.container}>
        {headerBar}
        <View style={styles.scrollContent}>
          {greetingBlock}
          <HomeSkeleton />
        </View>
        {notificationsModal}
      </View>
    );
  }

  if (showInitialLoad) {
    return (
      <View style={styles.container}>
        {headerBar}
        <View style={styles.scrollContent}>
          {greetingBlock}
          <ActivityIndicator style={styles.initialLoader} color={colors.accentGreen} />
        </View>
        {notificationsModal}
      </View>
    );
  }

  return (
    <View style={styles.container}>
      {headerBar}

      {showEmpty ? (
        <View style={styles.scrollArea}>
          <View style={styles.scrollContent}>
            {greetingBlock}
            {emptyPortfolioState}
          </View>
        </View>
      ) : (
        <FlatList
          ref={listRef}
          style={styles.scrollArea}
          data={displayHoldings}
          keyExtractor={(item) => item.ticker}
          ListHeaderComponent={
            <>
              {scrollListHeader}
              {displayHoldings.length > 0 ? (
                <Text style={styles.sectionLabel}>Portfolio</Text>
              ) : null}
            </>
          }
          ListFooterComponent={
            recentAlerts.length > 0 ? (
              <View>
                <Text style={styles.sectionLabel}>Alerts</Text>
                {recentAlerts.map((alert) => (
                  <PressableScale
                    key={alert.id}
                    style={styles.alertRow}
                    onPress={() =>
                      navigation.navigate('AlertDetail', {
                        alertId: alert.id,
                        ticker: alert.ticker ?? undefined,
                      })
                    }
                  >
                    <View style={styles.alertRowTop}>
                      <Text style={styles.alertTicker}>{alert.ticker}</Text>
                      <Text style={styles.alertType}>{alert.filing_type ?? 'Filing'}</Text>
                    </View>
                    <Text style={styles.alertSummary} numberOfLines={2}>
                      {alert.summary}
                    </Text>
                    <Text style={styles.alertTime}>{timeAgo(alert.delivered_at)}</Text>
                  </PressableScale>
                ))}
              </View>
            ) : null
          }
          renderItem={({ item }) => (
            <CompanyCard
              item={{
                ticker: item.ticker,
                company_name: item.company_name,
                last_filing_date: item.last_filing_date,
                last_filing_type: item.last_filing_type,
                material_changes_detected: item.material_changes_detected,
                unread_changes: item.unread_changes,
                latest_filing_alert_id: item.latest_filing_alert_id,
                latest_filing_id: item.latest_filing_id,
                build_status: item.build_status,
                data_status: item.data_status,
                change_summary: item.change_summary,
              }}
              stock={prices[item.ticker.toUpperCase()]}
              priceLoading={pricesLoading && !prices[item.ticker.toUpperCase()]}
              onPress={() =>
                navigation.navigate('CompanyProfile', {
                  ticker: item.ticker,
                  fromScreen: 'home',
                })
              }
              onPressChanges={
                item.material_changes_detected && item.latest_filing_alert_id
                  ? () =>
                      navigation.navigate('AlertDetail', {
                        alertId: item.latest_filing_alert_id!,
                        ticker: item.ticker,
                      })
                  : undefined
              }
              onPressFiling={
                item.latest_filing_id &&
                !item.material_changes_detected &&
                item.last_filing_date
                  ? () =>
                      navigation.navigate('FilingDetail', {
                        ticker: item.ticker,
                        filingId: item.latest_filing_id!,
                      })
                  : undefined
              }
              onRemove={() => confirmRemove(item.ticker)}
            />
          )}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={onRefresh}
              tintColor={colors.accentGreen}
              colors={[colors.accentGreen]}
            />
          }
          contentContainerStyle={[
            styles.scrollContent,
            { paddingBottom: listBottomPadding },
          ]}
          showsVerticalScrollIndicator={false}
        />
      )}

      {canAdd && displayHoldings.length > 0 && (
        <PressableScale
          style={[styles.addFab, { bottom: PORTFOLIO_CHAT_BAR_HEIGHT + spacing.sm }]}
          onPress={() => {
            if (!requireTrial(() => setModalVisible(true))) return;
          }}
          scaleTo={0.95}
        >
          <Plus size={22} color={colors.white} />
        </PressableScale>
      )}

      {!showEmpty && <PortfolioChatBar onPress={openChat} onSendPress={openChat} />}

      <Modal visible={modalVisible} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modal}>
            <Text style={styles.modalTitle}>Add Company</Text>
            <TextInput
              style={styles.input}
              placeholder="Ticker (e.g. AAPL)"
              placeholderTextColor={DARK_PLACEHOLDER}
              autoCapitalize="characters"
              value={newTicker}
              onChangeText={setNewTicker}
            />
            <PressableScale
              style={styles.modalPrimary}
              onPress={() => {
                if (!requireTrial(() => void addCompany(newTicker))) return;
              }}
              enableHaptic={false}
            >
              <Text style={styles.modalPrimaryText}>{adding ? 'Adding…' : 'Add'}</Text>
            </PressableScale>
            <PressableScale onPress={() => setModalVisible(false)}>
              <Text style={styles.cancel}>Cancel</Text>
            </PressableScale>
          </View>
        </View>
      </Modal>

      {notificationsModal}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  header: {
    backgroundColor: colors.background,
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  modalKeyboard: { flex: 1 },
  headerBrand: {
    ...typography.title,
    color: colors.textPrimary,
    fontWeight: '700',
    marginLeft: spacing.sm,
  },
  bellBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  bellDot: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.danger,
  },
  scrollArea: { flex: 1 },
  scrollContent: {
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
  greeting: {
    fontSize: 28,
    fontWeight: '700',
    color: colors.textPrimary,
    letterSpacing: -0.3,
  },
  greetingName: {
    letterSpacing: 0,
  },
  greetingSub: {
    fontSize: 13,
    fontWeight: '300',
    color: colors.textSecondary,
    marginTop: 2,
    marginBottom: spacing.base,
  },
  addFab: {
    position: 'absolute',
    right: spacing.lg,
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.accentGreen,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: colors.accentGreen,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.4,
    shadowRadius: 8,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: colors.overlay,
    justifyContent: 'flex-end',
  },
  modal: {
    backgroundColor: colors.cardBackground,
    padding: spacing.xl,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
  },
  modalTitle: { ...typography.title, marginBottom: spacing.md },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    marginBottom: spacing.md,
    ...typography.body,
    ...DARK_TEXT_INPUT,
  },
  modalPrimary: {
    backgroundColor: colors.accentGreen,
    paddingVertical: spacing.md,
    borderRadius: radius.md,
    alignItems: 'center',
  },
  modalPrimaryText: {
    ...typography.body,
    fontWeight: '700',
    color: colors.background,
  },
  cancel: {
    ...typography.body,
    textAlign: 'center',
    color: colors.textSecondary,
    marginTop: spacing.md,
  },
  emptyState: {
    alignItems: 'center',
    paddingHorizontal: spacing['2xl'],
    paddingTop: spacing['3xl'],
    paddingBottom: spacing['2xl'],
  },
  initialLoader: { marginTop: spacing['3xl'] },
  emptyIconWrap: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: colors.cardBackground,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.lg,
  },
  emptyTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.textPrimary,
    textAlign: 'center',
    marginBottom: spacing.md,
  },
  emptySubtitle: {
    fontSize: 15,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
    marginBottom: spacing['2xl'],
  },
  emptyPrimaryBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.accentGreen,
    borderRadius: 14,
    paddingVertical: spacing.base,
    paddingHorizontal: spacing['2xl'],
  },
  emptyPrimaryText: {
    fontSize: 16,
    fontWeight: '700',
    color: colors.background,
  },
  emptySecondaryBtn: {
    marginTop: spacing.base,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.xl,
  },
  emptySecondaryText: {
    fontSize: 15,
    fontWeight: '600',
    color: colors.accentGreen,
  },
  alertRow: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.base,
    marginBottom: spacing.sm,
  },
  alertRowTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: spacing.xs,
  },
  alertTicker: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  alertType: {
    fontSize: 12,
    fontWeight: '600',
    color: colors.textTertiary,
    textTransform: 'uppercase',
  },
  alertSummary: {
    fontSize: 14,
    color: colors.textSecondary,
    lineHeight: 20,
  },
  alertTime: {
    fontSize: 12,
    color: colors.textTertiary,
    marginTop: spacing.xs,
  },
});
