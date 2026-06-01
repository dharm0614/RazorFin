/** App Store review account — must match backend APPLE_REVIEWER_EMAIL. */
export const APPLE_REVIEWER_EMAIL = 'apple-review@razorfin.com';

export function isAppleReviewerEmail(email: string | null | undefined): boolean {
  return (email ?? '').trim().toLowerCase() === APPLE_REVIEWER_EMAIL;
}
