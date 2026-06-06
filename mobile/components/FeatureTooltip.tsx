import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
  type ViewStyle,
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';

import { colors, radius, spacing } from '../constants/theme';

interface FeatureTooltipProps {
  storageKey: string;
  title: string;
  description: string;
  onDismiss?: () => void;
  /** Positions the connector under the left or right action button. */
  align?: 'left' | 'right';
  style?: ViewStyle;
}

export function FeatureTooltip({
  storageKey,
  title,
  description,
  onDismiss,
  align = 'left',
  style,
}: FeatureTooltipProps) {
  const [visible, setVisible] = useState(false);
  const opacity = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    void (async () => {
      try {
        const seen = await AsyncStorage.getItem(storageKey);
        if (!seen) {
          setVisible(true);
          Animated.timing(opacity, {
            toValue: 1,
            duration: 400,
            useNativeDriver: true,
          }).start();
        }
      } catch {
        // Ignore storage errors
      }
    })();
  }, [opacity, storageKey]);

  const dismiss = () => {
    Animated.timing(opacity, {
      toValue: 0,
      duration: 200,
      useNativeDriver: true,
    }).start(async () => {
      try {
        await AsyncStorage.setItem(storageKey, 'true');
      } catch {
        // Ignore storage errors
      }
      setVisible(false);
      onDismiss?.();
    });
  };

  if (!visible) return null;

  return (
    <View style={[styles.wrap, style]}>
      <View
        style={[
          styles.connector,
          align === 'left' ? styles.connectorLeft : styles.connectorRight,
        ]}
      />
      <Animated.View style={[styles.card, { opacity }]}>
        <View style={styles.iconWrap}>
          <Ionicons name="sparkles" size={16} color={colors.accentGreen} />
        </View>
        <View style={styles.body}>
          <Text style={styles.title}>{title}</Text>
          <Text style={styles.description}>{description}</Text>
        </View>
        <TouchableOpacity onPress={dismiss} style={styles.closeBtn} hitSlop={8}>
          <Ionicons name="close" size={16} color={colors.textSecondary} />
        </TouchableOpacity>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    marginTop: 6,
    position: 'relative',
  },
  connector: {
    position: 'absolute',
    top: 0,
    width: 10,
    height: 10,
    backgroundColor: colors.cardGradientEnd,
    borderTopWidth: 1,
    borderLeftWidth: 1,
    borderColor: colors.accentGreen,
    transform: [{ rotate: '45deg' }],
    zIndex: 1,
  },
  connectorLeft: {
    left: '28%',
    marginLeft: -5,
  },
  connectorRight: {
    right: '28%',
    marginRight: -5,
  },
  card: {
    backgroundColor: colors.cardGradientEnd,
    borderRadius: radius.md,
    padding: 14,
    marginTop: 4,
    borderWidth: 1,
    borderColor: colors.accentGreen,
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
  },
  iconWrap: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.cardBackground,
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  body: {
    flex: 1,
  },
  title: {
    color: colors.accentGreen,
    fontSize: 13,
    fontWeight: '700',
    marginBottom: 4,
  },
  description: {
    color: '#D1D5DB',
    fontSize: 13,
    lineHeight: 18,
  },
  closeBtn: {
    padding: spacing.xs,
  },
});
