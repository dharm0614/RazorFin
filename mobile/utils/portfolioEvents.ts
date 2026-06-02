import type { Holding } from '../api/types';

type RemoveListener = (ticker: string) => void;
type AddListener = (holding: Holding) => void;

const removeListeners = new Set<RemoveListener>();
const addListeners = new Set<AddListener>();

export const portfolioEvents = {
  emitRemoved(ticker: string) {
    removeListeners.forEach((fn) => fn(ticker));
  },
  emitAdded(holding: Holding) {
    addListeners.forEach((fn) => fn(holding));
  },
  onRemoved(listener: RemoveListener) {
    removeListeners.add(listener);
    return () => removeListeners.delete(listener);
  },
  onAdded(listener: AddListener) {
    addListeners.add(listener);
    return () => addListeners.delete(listener);
  },
};
