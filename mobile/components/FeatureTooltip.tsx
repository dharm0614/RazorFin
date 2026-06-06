import React, { useEffect, useRef, useState } from 'react';
import { Animated, StyleSheet, Text, TouchableOpacity } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';

import { colors, radius } from '../constants/theme';

interface FeatureTooltipProps {
  storageKey: string;
  title: string;
  onDismiss?: () => void;
}

export function FeatureTooltip({ storageKey, title, onDismiss }: FeatureTooltipProps) {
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
            duration: 300,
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
    <Animated.View style={[styles.card, { opacity }]}>
      <Text style={styles.title}>✦ {title}</Text>
      <TouchableOpacity
        onPress={dismiss}
        hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
      >
        <Ionicons name="close" size={14} color={colors.textSecondary} />
      </TouchableOpacity>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.cardGradientEnd,
    borderRadius: radius.sm,
    paddingHorizontal: 12,
    paddingVertical: 8,
    marginTop: 6,
    borderWidth: 1,
    borderColor: 'rgba(0, 184, 92, 0.2)',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    alignSelf: 'flex-start',
  },
  title: {
    color: colors.accentGreen,
    fontSize: 12,
    fontWeight: '600',
    marginRight: 8,
  },
});
