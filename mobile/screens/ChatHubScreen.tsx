import React, { useCallback, useState } from 'react';
import {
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

import { portfolio } from '../api/client';
import type { Holding } from '../api/types';
import { PressableScale } from '../components/ui/PressableScale';
import { DEMO_HOLDINGS } from '../constants/demoPortfolio';
import { colors, radius, spacing, typography } from '../constants/theme';
import { useAuth } from '../context/AuthContext';
import { hasActiveSubscription } from '../utils/subscription';
import type { ChatStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<ChatStackParamList, 'ChatHub'>;

export function ChatHubScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const { user, userProfile } = useAuth();
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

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
      void load();
    }, [load])
  );

  const isDemoMode = !hasActiveSubscription(user, userProfile) && holdings.length === 0;
  const displayHoldings = holdings.length > 0 ? holdings : isDemoMode ? DEMO_HOLDINGS : [];

  const openChat = (ticker: string) => {
    navigation.navigate('Chat', {
      ticker,
      autoFocus: true,
      contextType: 'general',
    });
  };

  return (
    <View style={[styles.container, { paddingTop: insets.top + spacing.base }]}>
      <Text style={styles.title}>Chat</Text>
      <Text style={styles.subtitle}>Pick a company to ask AI about filings, earnings, and news.</Text>

      <FlatList
        data={displayHoldings}
        keyExtractor={(item) => item.ticker}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => {
            setRefreshing(true);
            void load();
          }} />
        }
        contentContainerStyle={styles.list}
        ListEmptyComponent={
          loading ? null : (
            <Text style={styles.empty}>Add companies to your portfolio to start chatting.</Text>
          )
        }
        renderItem={({ item }) => (
          <PressableScale style={styles.row} onPress={() => openChat(item.ticker)}>
            <View style={styles.rowIcon}>
              <Ionicons name="chatbubble-ellipses-outline" size={20} color={colors.primaryDark} />
            </View>
            <View style={styles.rowText}>
              <Text style={styles.ticker}>{item.ticker}</Text>
              {item.company_name ? (
                <Text style={styles.name} numberOfLines={1}>
                  {item.company_name}
                </Text>
              ) : null}
            </View>
            <Ionicons name="chevron-forward" size={18} color={colors.textTertiary} />
          </PressableScale>
        )}
      />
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
  list: {
    paddingBottom: spacing['2xl'],
    gap: spacing.sm,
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
