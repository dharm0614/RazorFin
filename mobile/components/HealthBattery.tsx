import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

const OUTLINE = '#4b5563';

function fillColor(score: number): string {
  if (score > 70) return '#22c55e';
  if (score >= 50) return '#eab308';
  return '#ef4444';
}

interface Props {
  score: number;
}

export function HealthBattery({ score }: Props) {
  const clamped = Math.max(0, Math.min(100, score));
  const color = fillColor(clamped);

  return (
    <View style={styles.wrap}>
      <View style={styles.nub} />
      <View style={styles.outline}>
        <View style={[styles.fill, { height: `${clamped}%`, backgroundColor: color }]} />
      </View>
      <Text style={[styles.score, { color }]}>{Math.round(clamped)}</Text>
    </View>
  );
}

const BATTERY_W = 28;
const BATTERY_H = 44;

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', width: 40 },
  nub: {
    width: 12,
    height: 5,
    borderWidth: 2,
    borderColor: OUTLINE,
    borderBottomWidth: 0,
    borderTopLeftRadius: 3,
    borderTopRightRadius: 3,
    marginBottom: -1,
    backgroundColor: 'transparent',
  },
  outline: {
    width: BATTERY_W,
    height: BATTERY_H,
    borderWidth: 2,
    borderColor: OUTLINE,
    borderRadius: 6,
    overflow: 'hidden',
    justifyContent: 'flex-end',
    backgroundColor: '#f9fafb',
  },
  fill: {
    width: '100%',
    borderBottomLeftRadius: 4,
    borderBottomRightRadius: 4,
  },
  score: {
    fontSize: 11,
    fontWeight: '700',
    marginTop: 4,
  },
});
