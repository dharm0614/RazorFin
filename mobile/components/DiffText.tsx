import React from 'react';
import { StyleSheet, Text } from 'react-native';

interface Op {
  type: string;
  text: string;
}

export function DiffText({ operations }: { operations: Op[] }) {
  return (
    <Text style={styles.base}>
      {operations.map((op, i) => {
        if (op.type === 'delete') {
          return (
            <Text key={i} style={styles.delete}>
              {op.text}
            </Text>
          );
        }
        if (op.type === 'insert') {
          return (
            <Text key={i} style={styles.insert}>
              {op.text}
            </Text>
          );
        }
        return <Text key={i}>{op.text}</Text>;
      })}
    </Text>
  );
}

const styles = StyleSheet.create({
  base: { fontSize: 15, lineHeight: 24, color: '#111827' },
  delete: {
    backgroundColor: 'rgba(239, 68, 68, 0.15)',
    textDecorationLine: 'line-through',
  },
  insert: {
    backgroundColor: 'rgba(34, 197, 94, 0.15)',
  },
});
