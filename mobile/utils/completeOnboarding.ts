import { emitOnboardingCompleted } from './onboardingGate';
import { setOnboardingCompleted } from './onboardingStorage';

export async function completeOnboardingForUser(email: string): Promise<void> {
  await setOnboardingCompleted(email);
  emitOnboardingCompleted();
}
