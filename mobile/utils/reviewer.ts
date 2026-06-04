/** Must match backend BYPASS_VERIFICATION_EMAILS / APPLE_REVIEWER_EMAIL. */
export const APPLE_REVIEWER_EMAIL = 'apple-review@razorfin.com';

export const BYPASS_VERIFICATION_EMAILS = [
  APPLE_REVIEWER_EMAIL,
  'REMOVED_EMAIL',
] as const;

export const EMAIL_VERIFIED_DEEP_LINK = 'razorfin://email-verified';

function normalizedEmail(email: string | null | undefined): string {
  return (email ?? '').trim().toLowerCase();
}

export function isBypassVerificationEmail(email: string | null | undefined): boolean {
  const normalized = normalizedEmail(email);
  return (BYPASS_VERIFICATION_EMAILS as readonly string[]).includes(normalized);
}

export function isAppleReviewerEmail(email: string | null | undefined): boolean {
  return normalizedEmail(email) === APPLE_REVIEWER_EMAIL;
}
