import React, { useEffect } from 'react';
import { StyleSheet, View, ViewStyle } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withSequence,
  withTiming,
} from 'react-native-reanimated';

import { colors } from '../../constants/theme';

type DotVariant = 'green' | 'amber' | 'gray' | 'unavailable';

interface Props {
  variant: DotVariant;
  pulse?: boolean;
  size?: number;
  style?: ViewStyle;
}

const VARIANT_COLORS: Record<DotVariant, string> = {
  green: colors.accentGreen,
  amber: colors.accentAmber,
  gray: colors.textSecondary,
  unavailable: colors.textTertiary,
};

const VARIANT_GLOW: Record<DotVariant, string> = {
  green: colors.glowGreen,
  amber: colors.glowAmber,
  gray: 'transparent',
  unavailable: 'transparent',
};

export function GlowingDot({ variant, pulse = false, size = 10, style }: Props) {
  const scale = useSharedValue(1);
  const glowOpacity = useSharedValue(0.6);

  useEffect(() => {
    if (!pulse) {
      scale.value = 1;
      glowOpacity.value = 0.5;
      return;
    }
    scale.value = withRepeat(
      withSequence(
        withTiming(1.35, { duration: 1000, easing: Easing.inOut(Easing.ease) }),
        withTiming(1, { duration: 1000, easing: Easing.inOut(Easing.ease) })
      ),
      -1,
      false
    );
    glowOpacity.value = withRepeat(
      withSequence(
        withTiming(1, { duration: 1000 }),
        withTiming(0.4, { duration: 1000 })
      ),
      -1,
      false
    );
  }, [pulse, scale, glowOpacity]);

  const dotStyle = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));

  const glowStyle = useAnimatedStyle(() => ({
    opacity: glowOpacity.value,
    transform: [{ scale: scale.value * 1.8 }],
  }));

  const color = VARIANT_COLORS[variant];
  const glow = VARIANT_GLOW[variant];

  return (
    <View style={[styles.wrap, { width: size * 2.5, height: size * 2.5 }, style]}>
      {glow !== 'transparent' ? (
        <Animated.View
          style={[
            styles.glow,
            glowStyle,
            {
              width: size,
              height: size,
              borderRadius: size / 2,
              backgroundColor: glow,
            },
          ]}
        />
      ) : null}
      <Animated.View
        style={[
          dotStyle,
          {
            width: size,
            height: size,
            borderRadius: size / 2,
            backgroundColor: color,
          },
          variant === 'unavailable' && styles.unavailable,
        ]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  glow: {
    position: 'absolute',
  },
  unavailable: {
    opacity: 0.5,
    borderWidth: 1,
    borderColor: colors.textTertiary,
  },
});
