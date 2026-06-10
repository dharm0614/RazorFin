/** RazorFin mobile app configuration. */

import { legacyColors } from './constants/theme';

const PRODUCTION_API_URL = 'https://razorfin-api-production.up.railway.app';
/** TEMP: point dev builds at Railway prod for on-device testing. Revert to LAN IP when done. */
const DEVELOPMENT_API_URL = PRODUCTION_API_URL;
// const DEVELOPMENT_API_URL = 'http://192.168.86.36:8000';

/** Production Railway URL for release/App Store builds; local IP in `__DEV__` only */
export const API_BASE_URL = __DEV__ ? DEVELOPMENT_API_URL : PRODUCTION_API_URL;

export const TERMS_URL = `${PRODUCTION_API_URL}/terms`;
export const PRIVACY_URL = `${PRODUCTION_API_URL}/privacy`;

export const APP_VERSION = '1.0.0';

export const TAGLINE = 'The information your portfolio deserves';

/** @deprecated Use `constants/theme` — kept for gradual migration */
export const COLORS = legacyColors;
