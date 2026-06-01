/** RazorFin mobile app configuration. */

import { legacyColors } from './constants/theme';

const PRODUCTION_API_URL = 'https://razorfin-api-production.up.railway.app';
/** LAN IP for Expo Go on a physical device during local backend dev */
const DEVELOPMENT_API_URL = 'http://192.168.86.36:8000';

/** Production Railway URL for release/App Store builds; local IP in `__DEV__` only */
export const API_BASE_URL = __DEV__ ? DEVELOPMENT_API_URL : PRODUCTION_API_URL;

export const TERMS_URL = `${API_BASE_URL}/terms`;
export const PRIVACY_URL = `${API_BASE_URL}/privacy`;

export const APP_VERSION = '1.0.0';

export const TAGLINE = 'The information your portfolio deserves';

/** @deprecated Use `constants/theme` — kept for gradual migration */
export const COLORS = legacyColors;
