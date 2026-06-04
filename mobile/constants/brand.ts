/** Auth / splash brand palette — deep forest, separate from in-app accent green. */

/** Transparent fin mark — never use logo.png (white matte) or default splash-icon placeholder. */
export const BRAND_MARK = require('../assets/brand-mark.png');

export const brand = {
  gradientTop: '#041F14',
  gradientBottom: '#0C5A38',
  gradientMid: '#083828',
  splashBackground: '#052E1C',
  markTileBg: 'rgba(255, 255, 255, 0.06)',
  markTileBorder: 'rgba(255, 255, 255, 0.12)',
} as const;

export const brandGradient = [brand.gradientTop, brand.gradientMid, brand.gradientBottom] as const;
