import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { BottomTabBarProps } from '@react-navigation/bottom-tabs';
import { Ionicons } from '@expo/vector-icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, spacing, typography } from '../../constants/theme';
import { PressableScale } from './PressableScale';
import { PulsingBadge } from './PulsingBadge';

const TAB_ICONS: Record<string, keyof typeof Ionicons.glyphMap> = {
  Home: 'home-outline',
  Search: 'search-outline',
  Alerts: 'notifications-outline',
  Chat: 'chatbubble-ellipses-outline',
};

interface Props extends BottomTabBarProps {
  unreadAlerts?: number;
}

export function CustomTabBar({ state, descriptors, navigation, unreadAlerts = 0 }: Props) {
  const insets = useSafeAreaInsets();

  return (
    <View style={[styles.bar, { paddingBottom: Math.max(insets.bottom, spacing.sm) }]}>
      {state.routes.map((route, index) => {
        const { options } = descriptors[route.key];
        const label =
          options.tabBarLabel !== undefined
            ? String(options.tabBarLabel)
            : options.title !== undefined
              ? options.title
              : route.name;
        const isFocused = state.index === index;
        const color = isFocused ? colors.primaryDark : colors.textTertiary;

        const onPress = () => {
          if (route.name === 'Home') {
            navigation.navigate('Home', { screen: 'Home' });
            return;
          }
          const event = navigation.emit({
            type: 'tabPress',
            target: route.key,
            canPreventDefault: true,
          });
          if (!isFocused && !event.defaultPrevented) {
            navigation.navigate(route.name);
          }
        };

        return (
          <PressableScale
            key={route.key}
            style={styles.tab}
            onPress={onPress}
            enableHaptic
          >
            {isFocused ? <View style={styles.indicator} /> : <View style={styles.indicatorSpacer} />}
            <View style={styles.iconWrap}>
              <Ionicons
                name={TAB_ICONS[route.name] ?? 'ellipse-outline'}
                size={24}
                color={color}
              />
              {route.name === 'Alerts' && unreadAlerts > 0 ? (
                <PulsingBadge count={unreadAlerts} />
              ) : null}
            </View>
            <Text style={[styles.label, { color }]}>{label}</Text>
          </PressableScale>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: colors.background,
    borderTopWidth: 1,
    borderTopColor: colors.borderLight,
    paddingTop: spacing.sm,
    minHeight: 83,
  },
  tab: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  indicator: {
    width: spacing.xl,
    height: 2,
    borderRadius: 1,
    backgroundColor: colors.primaryDark,
    marginBottom: spacing.xs,
  },
  indicatorSpacer: {
    height: 2,
    marginBottom: spacing.xs,
  },
  iconWrap: {
    position: 'relative',
    width: 28,
    height: 28,
    alignItems: 'center',
    justifyContent: 'center',
  },
  label: {
    ...typography.micro,
    fontSize: 10,
    marginTop: 2,
  },
});
