import type { MeResponse, UserProfile } from '../api/types';
import { isAppleReviewerEmail } from './reviewer';

const ACTIVE_STATUSES = new Set(['active', 'trialing']);

/** Subscription gate for trial/paywall — prefers API flag when present. */
export function hasActiveSubscription(
  user: MeResponse | null | undefined,
  profile?: UserProfile | null
): boolean {
  if (isAppleReviewerEmail(user?.email)) {
    return true;
  }
  if (user?.has_active_subscription === true) {
    return true;
  }
  const status = (user?.subscription_status ?? profile?.subscription_status ?? '').toLowerCase();
  if (ACTIVE_STATUSES.has(status)) {
    return true;
  }
  const plan = (user?.plan_type ?? profile?.plan_type ?? '').toLowerCase();
  return (plan === 'gold' || plan === 'platinum') && status === 'active';
}
