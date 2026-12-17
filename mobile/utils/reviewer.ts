/** Must match backend APPLE_REVIEWER_EMAIL plus REVIEWER_EMAILS. */
export const APPLE_REVIEWER_EMAIL = 'apple-review@razorfin.app';

/** Comma-separated. Inlined by Expo from EXPO_PUBLIC_REVIEWER_EMAILS at bundle time. */
function extraReviewerEmails(): string[] {
  const raw = process.env.EXPO_PUBLIC_REVIEWER_EMAILS ?? '';
  return raw
    .split(',')
    .map((part: string) => part.trim().toLowerCase())
    .filter((part: string) => part.length > 0);
}

export const EMAIL_VERIFIED_DEEP_LINK = 'razorfin://email-verified';
export const RESET_PASSWORD_DEEP_LINK_PREFIX = 'razorfin://reset-password';
export const LOGIN_DEEP_LINK = 'razorfin://login';

function normalizedEmail(email: string | null | undefined): string {
  return (email ?? '').trim().toLowerCase();
}

/** Verified Platinum, no paywall — founder + App Store review accounts. */
export function isBypassAccountEmail(email: string | null | undefined): boolean {
  const normalized = normalizedEmail(email);
  if (!normalized) return false;
  if (normalized === normalizedEmail(APPLE_REVIEWER_EMAIL)) return true;
  return extraReviewerEmails().includes(normalized);
}

export function isBypassVerificationEmail(email: string | null | undefined): boolean {
  return isBypassAccountEmail(email);
}

/** App Store review only — skips onboarding carousel for reviewers. */
export function isAppleReviewerEmail(email: string | null | undefined): boolean {
  return normalizedEmail(email) === APPLE_REVIEWER_EMAIL;
}
