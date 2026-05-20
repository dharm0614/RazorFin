import React, { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withSpring,
} from 'react-native-reanimated';

import { colors, healthColor, typography } from '../constants/theme';

const SHELL_W = 24;
const SHELL_H = 36;
const NUB_W = 8;
const NUB_H = 4;

interface Props {
  score: number;
}

export function HealthBattery({ score }: Props) {
  const clamped = Math.max(0, Math.min(100, score));
  const fillColor = healthColor(clamped);
  const fillHeight = useSharedValue(0);

  useEffect(() => {
    fillHeight.value = withSpring(clamped, {
      damping: 14,
      stiffness: 120,
      mass: 0.8,
    });
  }, [clamped, fillHeight]);

  const maxFill = SHELL_H - 6;
  const fillStyle = useAnimatedStyle(() => ({
    height: (fillHeight.value / 100) * maxFill,
  }));

  return (
    <View style={styles.wrap}>
      <View style={[styles.nub, { borderColor: fillColor }]} />
      <View style={[styles.shell, { borderColor: fillColor }]}>
        <Animated.View
          style={[
            styles.fill,
            { backgroundColor: fillColor },
            fillStyle,
          ]}
        />
      </View>
      <Text style={[styles.score, { color: fillColor }]}>{Math.round(clamped)}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    alignItems: 'center',
    width: 32,
  },
  nub: {
    width: NUB_W,
    height: NUB_H,
    borderWidth: 2,
    borderBottomWidth: 0,
    borderTopLeftRadius: 2,
    borderTopRightRadius: 2,
    marginBottom: -1,
  },
  shell: {
    width: SHELL_W,
    height: SHELL_H,
    borderWidth: 2,
    borderRadius: 6,
    overflow: 'hidden',
    justifyContent: 'flex-end',
    backgroundColor: colors.background,
  },
  fill: {
    width: '100%',
    borderRadius: 3,
    marginHorizontal: 2,
    marginBottom: 2,
    maxWidth: SHELL_W - 4,
  },
  score: {
    ...typography.micro,
    fontSize: 12,
    fontWeight: '700',
    marginTop: 4,
  },
});
