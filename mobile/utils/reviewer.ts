/** Must match backend BYPASS_EMAILS / APPLE_REVIEWER_EMAIL. */
export const APPLE_REVIEWER_EMAIL = 'apple-review@razorfin.app';

export const BYPASS_EMAILS = [
  APPLE_REVIEWER_EMAIL,
  'REMOVED_EMAIL',
] as const;

export const EMAIL_VERIFIED_DEEP_LINK = 'razorfin://email-verified';
export const RESET_PASSWORD_DEEP_LINK_PREFIX = 'razorfin://reset-password';
export const LOGIN_DEEP_LINK = 'razorfin://login';

function normalizedEmail(email: string | null | undefined): string {
  return (email ?? '').trim().toLowerCase();
}

/** Verified Platinum, no paywall — founder + App Store review accounts. */
export function isBypassAccountEmail(email: string | null | undefined): boolean {
  const normalized = normalizedEmail(email);
  return (BYPASS_EMAILS as readonly string[]).includes(normalized);
}

export function isBypassVerificationEmail(email: string | null | undefined): boolean {
  return isBypassAccountEmail(email);
}

/** App Store review only — skips onboarding carousel for reviewers. */
export function isAppleReviewerEmail(email: string | null | undefined): boolean {
  return normalizedEmail(email) === APPLE_REVIEWER_EMAIL;
}
