/** RazorFin mobile app configuration. */

import { legacyColors } from './constants/theme';

// LAN IP for Expo Go on a physical device (simulator can use localhost)
export const API_BASE_URL = 'http://192.168.86.36:8000';

export const TERMS_URL = `${API_BASE_URL}/terms`;
export const PRIVACY_URL = `${API_BASE_URL}/privacy`;

export const APP_VERSION = '1.0.0';

export const TAGLINE = 'The information your portfolio deserves';

/** @deprecated Use `constants/theme` — kept for gradual migration */
export const COLORS = legacyColors;
