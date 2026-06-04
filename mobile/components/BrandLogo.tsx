import React from 'react';
import { Image, StyleSheet, View, ViewStyle } from 'react-native';

import { BRAND_MARK, brand } from '../constants/brand';

type Props = {
  size?: number;
  /** Frosted tile behind the mark on gradient screens */
  showTile?: boolean;
  style?: ViewStyle;
};

export function BrandLogo({ size = 96, showTile = true, style }: Props) {
  const markSize = Math.round(size * 0.92);
  const tileSize = Math.round(size * 1.08);
  const radius = Math.round(size * 0.2);

  const mark = (
    <Image
      source={BRAND_MARK}
      style={[styles.mark, { width: markSize, height: markSize }]}
      resizeMode="contain"
    />
  );

  if (!showTile) {
    return <View style={[styles.plain, style]}>{mark}</View>;
  }

  return (
    <View
      style={[
        styles.tile,
        {
          width: tileSize,
          height: tileSize,
          borderRadius: radius,
        },
        style,
      ]}
    >
      {mark}
    </View>
  );
}

const styles = StyleSheet.create({
  plain: {
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'transparent',
  },
  tile: {
    backgroundColor: brand.markTileBg,
    borderWidth: 1,
    borderColor: brand.markTileBorder,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  mark: {
    backgroundColor: 'transparent',
  },
});
