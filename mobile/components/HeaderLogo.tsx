import React from 'react';

import { BrandLogo } from './BrandLogo';

type Props = {
  size?: number;
};

export function HeaderLogo({ size = 28 }: Props) {
  return <BrandLogo size={size} showTile={false} />;
}
