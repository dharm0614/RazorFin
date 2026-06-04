import React, { useEffect } from 'react';
import { Image, StyleSheet, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';

import { BRAND_MARK } from '../../constants/brand';
import { spacing } from '../../constants/theme';

export function SpinningLogoRefresh({ visible }: { visible: boolean }) {
  const rotation = useSharedValue(0);

  useEffect(() => {
    if (!visible) {
      rotation.value = 0;
      return;
    }
    rotation.value = withRepeat(
      withTiming(360, { duration: 900, easing: Easing.linear }),
      -1,
      false
    );
  }, [visible, rotation]);

  const spinStyle = useAnimatedStyle(() => ({
    transform: [{ rotate: `${rotation.value}deg` }],
  }));

  if (!visible) return null;

  return (
    <View style={styles.wrap}>
      <Animated.View style={spinStyle}>
        <Image source={BRAND_MARK} style={styles.logo} resizeMode="contain" />
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    alignItems: 'center',
    paddingVertical: spacing.md,
  },
  logo: {
    width: 28,
    height: 28,
  },
});
