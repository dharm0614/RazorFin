import type { MeResponse, UserProfile } from '../api/types';

const ACTIVE_STATUSES = new Set(['active', 'trialing']);

/** Read-only subscription check for display logic (e.g. demo portfolio). Not for navigation. */
export function hasActiveSubscription(
  user: MeResponse | null | undefined,
  profile?: UserProfile | null
): boolean {
  const status = user?.subscription_status ?? profile?.subscription_status ?? '';
  return ACTIVE_STATUSES.has(status);
}
