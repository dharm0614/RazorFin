import React, { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { BottomTabBarProps } from '@react-navigation/bottom-tabs';
import { Bell, Home, LucideIcon, MessageCircle, Search } from 'lucide-react-native';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withSpring,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, spacing, typography } from '../../constants/theme';
import { navigateHomeTab } from '../../navigation/homeTabPress';
import { PressableScale } from './PressableScale';
import { PulsingBadge } from './PulsingBadge';

const TAB_ICONS: Record<string, LucideIcon> = {
  Home,
  Search,
  Alerts: Bell,
  Chat: MessageCircle,
};

interface Props extends BottomTabBarProps {
  unreadAlerts?: number;
}

function TabIcon({
  name,
  focused,
  color,
}: {
  name: string;
  focused: boolean;
  color: string;
}) {
  const scale = useSharedValue(focused ? 1.1 : 1);

  useEffect(() => {
    scale.value = withSpring(focused ? 1.12 : 1, { damping: 12, stiffness: 280 });
  }, [focused, scale]);

  const animStyle = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));

  const Icon = TAB_ICONS[name] ?? Home;
  return (
    <Animated.View style={animStyle}>
      <Icon size={22} color={color} />
    </Animated.View>
  );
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
        const color = isFocused ? colors.accentGreen : colors.textSecondary;

        const onPress = () => {
          if (route.name === 'Home') {
            navigateHomeTab(navigation, state, isFocused);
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
          <PressableScale key={route.key} style={styles.tab} onPress={onPress} enableHaptic>
            {isFocused ? <View style={styles.indicator} /> : <View style={styles.indicatorSpacer} />}
            <View style={styles.iconWrap}>
              <TabIcon name={route.name} focused={isFocused} color={color} />
              {route.name === 'Alerts' && unreadAlerts > 0 ? (
                <PulsingBadge count={unreadAlerts} />
              ) : null}
            </View>
            <Text style={[styles.label, { color, fontWeight: isFocused ? '600' : '400' }]}>
              {label}
            </Text>
          </PressableScale>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: colors.cardBackground,
    borderTopWidth: 1,
    borderTopColor: colors.border,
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
    backgroundColor: colors.accentGreen,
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
