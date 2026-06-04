import React from 'react';
import { Image, StyleSheet, View } from 'react-native';

/** Dark green matches splash — blends logo.png white matte edge on dark UI. */
const LOGO_BACKDROP = '#0A3D2A';

type Props = {
  size?: number;
};

export function HeaderLogo({ size = 28 }: Props) {
  const inner = Math.round(size * 0.82);
  return (
    <View
      style={[
        styles.wrap,
        {
          width: size,
          height: size,
          borderRadius: Math.round(size * 0.22),
        },
      ]}
    >
      <Image
        source={require('../assets/logo.png')}
        style={{ width: inner, height: inner }}
        resizeMode="contain"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    backgroundColor: LOGO_BACKDROP,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
});
