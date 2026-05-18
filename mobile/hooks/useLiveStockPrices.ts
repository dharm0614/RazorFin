import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  fetchMultipleStockPrices,
  type StockPriceData,
} from '../api/stockPrices';

const REFRESH_MS = 60_000;

export function useLiveStockPrices(tickers: string[]) {
  const tickerKey = useMemo(
    () => [...new Set(tickers.map((t) => t.toUpperCase()).filter(Boolean))].sort().join(','),
    [tickers]
  );
  const tickerList = useMemo(() => (tickerKey ? tickerKey.split(',') : []), [tickerKey]);

  const [prices, setPrices] = useState<Record<string, StockPriceData>>({});
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (tickerList.length === 0) {
      setPrices({});
      setLoading(false);
      return;
    }
    setLoading(true);
    const data = await fetchMultipleStockPrices(tickerList);
    setPrices(data);
    setLoading(false);
  }, [tickerList]);

  useEffect(() => {
    load();
    const interval = setInterval(load, REFRESH_MS);
    return () => clearInterval(interval);
  }, [load]);

  return { prices, loading, refresh: load };
}
