import React, { useEffect } from 'react';
import { StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';
import { LinearGradient } from 'expo-linear-gradient';

import { colors, radius } from '../../constants/theme';

interface Props {
  width: number | `${number}%`;
  height: number;
  style?: StyleProp<ViewStyle>;
  borderRadius?: number;
}

export function Shimmer({ width, height, style, borderRadius = radius.sm }: Props) {
  const translateX = useSharedValue(-200);

  useEffect(() => {
    translateX.value = withRepeat(
      withTiming(200, { duration: 1200, easing: Easing.linear }),
      -1,
      false
    );
  }, [translateX]);

  const animatedStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: translateX.value }],
  }));

  return (
    <View
      style={[
        styles.base,
        { width, height, borderRadius, overflow: 'hidden' },
        style,
      ]}
    >
      <Animated.View style={[styles.shimmerWrap, animatedStyle]}>
        <LinearGradient
          colors={['#e8eff0', '#f4f7f8', '#e8eff0']}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 0 }}
          style={styles.gradient}
        />
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: colors.border,
  },
  shimmerWrap: {
    width: '200%',
    height: '100%',
  },
  gradient: {
    flex: 1,
    width: '100%',
  },
});
