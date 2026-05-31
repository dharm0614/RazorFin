type Listener = () => void;

const listeners = new Set<Listener>();

export function subscribeOnboardingCompleted(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function emitOnboardingCompleted(): void {
  listeners.forEach((fn) => fn());
}
