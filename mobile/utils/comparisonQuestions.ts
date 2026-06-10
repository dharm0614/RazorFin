/** Suggested questions shown on Compare screen and Compare → Ask AI empty state. */
export const COMPARE_SUGGESTED_QUESTIONS = [
  'How do these companies compare on profitability?',
  'Which has the strongest insider buying?',
  'Which looks most attractive based on valuation?',
  'Which has the most concerning recent filing language?',
] as const;

export function comparisonQuestions(_tickers: string[]): string[] {
  return [...COMPARE_SUGGESTED_QUESTIONS];
}
