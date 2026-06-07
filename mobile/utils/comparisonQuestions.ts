export function comparisonQuestions(tickers: string[]): string[] {
  if (tickers.length < 2) return [];
  return [
    `Which of ${tickers.join(' or ')} has stronger revenue growth?`,
    `Compare margins and profitability between ${tickers.join(' and ')}`,
    `Which has better insider buying signals right now?`,
    `Which looks more attractive on valuation?`,
    `What are the biggest risks in each company's latest filing?`,
    `Which would you buy today and why?`,
  ];
}
