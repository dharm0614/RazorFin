/** Reveal streamed API chunks word-by-word for a natural typing rhythm. */

export type WordStreamReveal = {
  push: (chunk: string) => void;
  flush: () => Promise<void>;
  reset: () => void;
  getFullText: () => string;
};

export function createWordStreamReveal(options: {
  onUpdate: (displayText: string) => void;
  wordDelayMs?: number;
}): WordStreamReveal {
  let accumulated = '';
  let queue: string[] = [];
  let timer: ReturnType<typeof setTimeout> | null = null;
  let draining = false;
  const delay = options.wordDelayMs ?? 30;

  const tokenize = (chunk: string): string[] => chunk.match(/\S+\s*|\s+/g) ?? (chunk ? [chunk] : []);

  const clearTimer = () => {
    if (timer) {
      clearTimeout(timer);
      timer = null;
    }
  };

  const step = () => {
    if (queue.length === 0) {
      draining = false;
      clearTimer();
      return;
    }
    const word = queue.shift()!;
    accumulated += word;
    options.onUpdate(accumulated);
    timer = setTimeout(step, delay);
  };

  const scheduleDrain = () => {
    if (draining) return;
    draining = true;
    step();
  };

  return {
    push(chunk: string) {
      if (!chunk) return;
      queue.push(...tokenize(chunk));
      scheduleDrain();
    },
    flush() {
      return new Promise((resolve) => {
        const wait = () => {
          if (queue.length === 0 && !draining) {
            resolve();
            return;
          }
          setTimeout(wait, 20);
        };
        wait();
      });
    },
    reset() {
      accumulated = '';
      queue = [];
      clearTimer();
      draining = false;
    },
    getFullText() {
      return accumulated;
    },
  };
}
