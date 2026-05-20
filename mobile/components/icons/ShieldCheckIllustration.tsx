import React from 'react';
import Svg, { Circle, Path } from 'react-native-svg';

import { colors } from '../../constants/theme';

export function ShieldCheckIllustration() {
  return (
    <Svg width={88} height={88} viewBox="0 0 88 88" fill="none">
      <Circle cx={44} cy={44} r={44} fill={colors.receiptCurrentBg} />
      <Path
        d="M44 16L24 26v18c0 12.2 8.4 23.6 20 26.4 11.6-2.8 20-14.2 20-26.4V26L44 16z"
        fill={colors.primaryDark}
        opacity={0.15}
      />
      <Path
        d="M44 20L28 28v16c0 10 7 19.4 16 21.8 9-2.4 16-11.8 16-21.8V28L44 20z"
        stroke={colors.primaryDark}
        strokeWidth={2.5}
        fill={colors.white}
      />
      <Path
        d="M36 44l6 6 12-12"
        stroke={colors.accentGreen}
        strokeWidth={3}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}
