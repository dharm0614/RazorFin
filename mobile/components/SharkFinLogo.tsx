import React from 'react';
import Svg, { Path } from 'react-native-svg';

interface Props {
  size?: number;
  color?: string;
}

export function SharkFinLogo({ size = 80, color = '#ffffff' }: Props) {
  return (
    <Svg width={size} height={size} viewBox="0 0 100 100" fill="none">
      <Path
        d="M50 8 L88 72 L72 72 L50 48 L28 72 L12 72 Z"
        fill={color}
      />
      <Path
        d="M50 48 L62 88 L50 78 L38 88 Z"
        fill={color}
        opacity={0.85}
      />
    </Svg>
  );
}
