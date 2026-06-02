import React, { useEffect, useState } from 'react';
import { Text, TextStyle } from 'react-native';

interface Props {
  value: number;
  formatter?: (n: number) => string;
  duration?: number;
  style?: TextStyle;
}

export function AnimatedNumber({
  value,
  formatter = (n) => n.toFixed(2),
  duration = 400,
  style,
}: Props) {
  const [display, setDisplay] = useState(value);

  useEffect(() => {
    const start = display;
    const diff = value - start;
    if (Math.abs(diff) < 0.001) {
      setDisplay(value);
      return;
    }
    const startTime = Date.now();
    const tick = () => {
      const elapsed = Date.now() - startTime;
      const t = Math.min(1, elapsed / duration);
      const eased = 1 - (1 - t) ** 3;
      setDisplay(start + diff * eased);
      if (t < 1) {
        requestAnimationFrame(tick);
      }
    };
    requestAnimationFrame(tick);
  }, [value, duration]);

  return <Text style={style}>{formatter(display)}</Text>;
}
