import { useCallback, useState } from 'react';
import { useFocusEffect } from '@react-navigation/native';

import { alerts } from '../api/client';

export function useUnreadAlertCount(): number {
  const [count, setCount] = useState(0);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      (async () => {
        try {
          const res = await alerts.list(1, 50);
          const unread = res.items.filter((a) => !a.is_read).length;
          if (!cancelled) setCount(unread);
        } catch {
          if (!cancelled) setCount(0);
        }
      })();
      return () => {
        cancelled = true;
      };
    }, [])
  );

  return count;
}
