import React, { useState } from 'react';
import { LayoutAnimation, Platform, StyleSheet, Text, UIManager, View } from 'react-native';
import Animated, { FadeInDown } from 'react-native-reanimated';

import { colors, radius, spacing, typography } from '../../constants/theme';
import { PressableScale } from './PressableScale';

if (Platform.OS === 'android' && UIManager.setLayoutAnimationEnabledExperimental) {
  UIManager.setLayoutAnimationEnabledExperimental(true);
}

export type TimelineDotColor = 'green' | 'amber' | 'blue' | 'red' | 'gray';

export interface TimelineItem {
  id: string;
  title: string;
  subtitle?: string;
  preview?: string;
  dotColor: TimelineDotColor;
  onPress?: () => void;
}

const DOT_COLORS: Record<TimelineDotColor, string> = {
  green: colors.accentGreen,
  amber: colors.accentAmber,
  blue: colors.accentBlue,
  red: colors.danger,
  gray: colors.textSecondary,
};

interface Props {
  items: TimelineItem[];
  expandable?: boolean;
}

export function Timeline({ items, expandable = false }: Props) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const onItemPress = (item: TimelineItem) => {
    if (expandable && item.preview) {
      LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
      setExpandedId((prev) => (prev === item.id ? null : item.id));
      return;
    }
    item.onPress?.();
  };

  return (
    <View style={styles.container}>
      {items.map((item, index) => {
        const isLast = index === items.length - 1;
        const isExpanded = expandedId === item.id;
        return (
          <Animated.View key={item.id} entering={FadeInDown.delay(index * 40).duration(300)}>
            <PressableScale
              style={styles.row}
              onPress={() => onItemPress(item)}
              disabled={!item.onPress && !(expandable && item.preview)}
            >
              <View style={styles.rail}>
                <View
                  style={[styles.dot, { backgroundColor: DOT_COLORS[item.dotColor] }]}
                />
                {!isLast ? <View style={styles.line} /> : null}
              </View>
              <View style={styles.content}>
                <Text style={styles.title}>{item.title}</Text>
                {item.subtitle ? (
                  <Text style={styles.subtitle}>{item.subtitle}</Text>
                ) : null}
                {isExpanded && item.preview ? (
                  <View style={styles.preview}>
                    <Text style={styles.previewText} numberOfLines={4}>
                      {item.preview}
                    </Text>
                    {item.onPress ? (
                      <Text style={styles.previewLink}>Tap again for full document →</Text>
                    ) : null}
                  </View>
                ) : null}
              </View>
            </PressableScale>
          </Animated.View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingVertical: spacing.xs,
  },
  row: {
    flexDirection: 'row',
    marginBottom: spacing.sm,
  },
  rail: {
    width: 24,
    alignItems: 'center',
  },
  dot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    marginTop: 4,
  },
  line: {
    flex: 1,
    width: 2,
    backgroundColor: colors.border,
    marginTop: 4,
    minHeight: 24,
  },
  content: {
    flex: 1,
    paddingBottom: spacing.sm,
  },
  title: {
    ...typography.body,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  subtitle: {
    ...typography.caption,
    marginTop: 2,
    lineHeight: 18,
  },
  preview: {
    marginTop: spacing.sm,
    backgroundColor: colors.background,
    borderRadius: radius.sm,
    padding: spacing.md,
    borderLeftWidth: 3,
    borderLeftColor: colors.accentAmber,
  },
  previewText: {
    ...typography.caption,
    color: colors.textSecondary,
    lineHeight: 20,
  },
  previewLink: {
    ...typography.micro,
    color: colors.accentGreen,
    marginTop: spacing.sm,
    fontWeight: '600',
  },
});
