import React from 'react';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

import { colors } from '../../constants/theme';

export function PortfolioChartIllustration() {
  return (
    <Svg width={88} height={88} viewBox="0 0 88 88" fill="none">
      <Circle cx={44} cy={44} r={44} fill={colors.receiptCurrentBg} />
      <Rect x={20} y={52} width={10} height={20} rx={3} fill={colors.accentGreen} opacity={0.5} />
      <Rect x={36} y={40} width={10} height={32} rx={3} fill={colors.accentGreen} />
      <Rect x={52} y={28} width={10} height={44} rx={3} fill={colors.primaryDark} opacity={0.35} />
      <Path
        d="M18 58h52"
        stroke={colors.border}
        strokeWidth={2}
        strokeLinecap="round"
      />
    </Svg>
  );
}
