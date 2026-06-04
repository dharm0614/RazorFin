import React, { useCallback, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { chat, portfolio, type ChatSessionSummary } from '../api/client';
import type { Holding } from '../api/types';
import { PressableScale } from '../components/ui/PressableScale';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { ChatStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<ChatStackParamList, 'ChatHub'>;

type HubRow =
  | { kind: 'section'; id: string; title: string }
  | { kind: 'portfolio' }
  | { kind: 'session'; session: ChatSessionSummary }
  | { kind: 'holding'; holding: Holding };

function formatSessionDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate();
  if (sameDay) {
    return d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  }
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function sessionSubtitle(session: ChatSessionSummary): string {
  if (session.ticker === 'PORTFOLIO' || session.context_type === 'portfolio') {
    return 'Portfolio';
  }
  if (session.ticker) return session.ticker;
  return 'Chat';
}

export function ChatHubScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [sessionRows, holdingRows] = await Promise.all([
        chat.listSessions(),
        portfolio.holdings(),
      ]);
      setSessions(sessionRows);
      setHoldings(holdingRows);
    } catch {
      setSessions([]);
      setHoldings([]);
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

  const rows = useMemo((): HubRow[] => {
    const list: HubRow[] = [{ kind: 'section', id: 'start', title: 'Start new' }, { kind: 'portfolio' }];
    if (sessions.length > 0) {
      list.push({ kind: 'section', id: 'recent', title: 'Recent' });
      for (const session of sessions) {
        list.push({ kind: 'session', session });
      }
    }
    if (holdings.length > 0) {
      list.push({ kind: 'section', id: 'holdings', title: 'Ask about a holding' });
      for (const holding of holdings) {
        list.push({ kind: 'holding', holding });
      }
    }
    return list;
  }, [sessions, holdings]);

  const openPortfolioChat = () => {
    navigation.navigate('Chat', {
      ticker: 'PORTFOLIO',
      contextType: 'portfolio',
      autoFocus: true,
    });
  };

  const openSession = (session: ChatSessionSummary) => {
    navigation.navigate('Chat', {
      ticker: session.ticker || 'PORTFOLIO',
      contextType:
        session.context_type === 'portfolio' || session.ticker === 'PORTFOLIO'
          ? 'portfolio'
          : (session.context_type as 'general') ?? 'general',
      sessionId: session.id,
    });
  };

  const openHoldingChat = (ticker: string) => {
    navigation.navigate('Chat', {
      ticker,
      autoFocus: true,
      contextType: 'general',
    });
  };

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.base }]}>
      <Text style={styles.title}>Chat</Text>
      <Text style={styles.subtitle}>
        Your past AI conversations are saved here. Ask about your portfolio or any holding.
      </Text>

      {loading ? (
        <ActivityIndicator style={styles.loader} color={colors.primaryDark} />
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(item) => {
            if (item.kind === 'section') return item.id;
            if (item.kind === 'portfolio') return 'portfolio';
            if (item.kind === 'session') return item.session.id;
            return item.holding.ticker;
          }}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => {
                setRefreshing(true);
                void load();
              }}
            />
          }
          contentContainerStyle={styles.list}
          ListEmptyComponent={
            <Text style={styles.empty}>
              Start a conversation from Home or pick a company below.
            </Text>
          }
          renderItem={({ item }) => {
            if (item.kind === 'section') {
              return <Text style={styles.sectionTitle}>{item.title}</Text>;
            }
            if (item.kind === 'portfolio') {
              return (
                <PressableScale style={styles.row} onPress={openPortfolioChat}>
                  <View style={[styles.rowIcon, styles.rowIconPortfolio]}>
                    <Ionicons name="pie-chart-outline" size={20} color={colors.primaryDark} />
                  </View>
                  <View style={styles.rowText}>
                    <Text style={styles.ticker}>Your portfolio</Text>
                    <Text style={styles.name} numberOfLines={1}>
                      Risks, themes, and questions across all holdings
                    </Text>
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={colors.textTertiary} />
                </PressableScale>
              );
            }
            if (item.kind === 'session') {
              const { session } = item;
              return (
                <PressableScale style={styles.row} onPress={() => openSession(session)}>
                  <View style={styles.rowIcon}>
                    <Ionicons name="chatbubbles-outline" size={20} color={colors.primaryDark} />
                  </View>
                  <View style={styles.rowText}>
                    <Text style={styles.ticker} numberOfLines={1}>
                      {session.title}
                    </Text>
                    <Text style={styles.name} numberOfLines={1}>
                      {sessionSubtitle(session)} · {formatSessionDate(session.updated_at)}
                    </Text>
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={colors.textTertiary} />
                </PressableScale>
              );
            }
            const { holding } = item;
            return (
              <PressableScale
                style={styles.row}
                onPress={() => openHoldingChat(holding.ticker)}
              >
                <View style={styles.rowIcon}>
                  <Ionicons name="chatbubble-ellipses-outline" size={20} color={colors.primaryDark} />
                </View>
                <View style={styles.rowText}>
                  <Text style={styles.ticker}>{holding.ticker}</Text>
                  {holding.company_name ? (
                    <Text style={styles.name} numberOfLines={1}>
                      {holding.company_name}
                    </Text>
                  ) : null}
                </View>
                <Ionicons name="chevron-forward" size={18} color={colors.textTertiary} />
              </PressableScale>
            );
          }}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
    paddingHorizontal: spacing.base,
  },
  title: {
    ...typography.headline,
    color: colors.textPrimary,
  },
  subtitle: {
    ...typography.body,
    color: colors.textSecondary,
    marginTop: spacing.xs,
    marginBottom: spacing.lg,
  },
  loader: {
    marginTop: spacing['2xl'],
  },
  list: {
    paddingBottom: spacing['2xl'],
    gap: spacing.sm,
  },
  sectionTitle: {
    ...typography.caption,
    color: colors.textSecondary,
    fontWeight: '600',
    textTransform: 'uppercase',
    letterSpacing: 0.6,
    marginTop: spacing.md,
    marginBottom: spacing.xs,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: spacing.base,
    backgroundColor: colors.white,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.borderLight,
  },
  rowIcon: {
    width: 40,
    height: 40,
    borderRadius: radius.md,
    backgroundColor: colors.inputBackground,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: spacing.md,
  },
  rowIconPortfolio: {
    backgroundColor: colors.inputBackground,
  },
  rowText: {
    flex: 1,
    minWidth: 0,
  },
  ticker: {
    ...typography.title,
    color: colors.textPrimary,
    fontWeight: '600',
  },
  name: {
    ...typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  empty: {
    ...typography.body,
    color: colors.textSecondary,
    textAlign: 'center',
    marginTop: spacing['2xl'],
  },
});
