import { RESET_PASSWORD_DEEP_LINK_PREFIX } from './reviewer';

/** Extract reset token from razorfin:// or https reset-password URLs. */
export function parsePasswordResetToken(url: string): string | null {
  const trimmed = url.trim();
  if (!trimmed) return null;

  const lower = trimmed.toLowerCase();
  if (
    !lower.includes('reset-password') &&
    !lower.startsWith(RESET_PASSWORD_DEEP_LINK_PREFIX.toLowerCase())
  ) {
    return null;
  }

  const queryIndex = trimmed.indexOf('?');
  if (queryIndex >= 0) {
    const query = trimmed.slice(queryIndex + 1);
    for (const part of query.split('&')) {
      const [key, ...rest] = part.split('=');
      if (key?.toLowerCase() === 'token' && rest.length > 0) {
        try {
          return decodeURIComponent(rest.join('='));
        } catch {
          return rest.join('=');
        }
      }
    }
  }

  const schemeSplit = trimmed.split('reset-password/');
  if (schemeSplit.length > 1) {
    const segment = schemeSplit[1]?.split(/[?#]/)[0];
    if (segment) {
      try {
        return decodeURIComponent(segment);
      } catch {
        return segment;
      }
    }
  }

  return null;
}

export function isPasswordResetDeepLink(url: string): boolean {
  return parsePasswordResetToken(url) != null;
}
