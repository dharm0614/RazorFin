export interface StockPriceData {
  price: number;
  change: number;
  changePercent: number;
  isUp: boolean;
}

interface YahooChartResponse {
  chart?: {
    result?: Array<{
      meta?: {
        regularMarketPrice?: number;
        chartPreviousClose?: number;
      };
    }>;
  };
}

export async function fetchStockPrice(ticker: string): Promise<StockPriceData | null> {
  try {
    const symbol = encodeURIComponent(ticker.toUpperCase());
    const url = `https://query1.finance.yahoo.com/v8/finance/chart/${symbol}?interval=1d&range=1d`;
    const response = await fetch(url, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (compatible; RazorFin/1.0)',
        Accept: 'application/json',
      },
    });
    if (!response.ok) {
      return null;
    }

    const data = (await response.json()) as YahooChartResponse;
    const meta = data.chart?.result?.[0]?.meta;
    if (!meta) {
      return null;
    }

    const price = meta.regularMarketPrice;
    const previousClose = meta.chartPreviousClose;
    if (price == null || previousClose == null || previousClose === 0) {
      return null;
    }

    const change = price - previousClose;
    const changePercent = (change / previousClose) * 100;

    return {
      price,
      change,
      changePercent,
      isUp: change >= 0,
    };
  } catch {
    return null;
  }
}

export async function fetchMultipleStockPrices(
  tickers: string[]
): Promise<Record<string, StockPriceData>> {
  const unique = [...new Set(tickers.map((t) => t.toUpperCase()).filter(Boolean))];
  if (unique.length === 0) {
    return {};
  }

  const entries = await Promise.all(
    unique.map(async (ticker) => {
      const data = await fetchStockPrice(ticker);
      return [ticker, data] as const;
    })
  );

  const result: Record<string, StockPriceData> = {};
  for (const [ticker, data] of entries) {
    if (data) {
      result[ticker] = data;
    }
  }
  return result;
}
