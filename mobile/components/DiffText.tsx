import React from 'react';
import { StyleSheet, Text } from 'react-native';

import { colors } from '../constants/theme';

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
        return (
          <Text key={i} style={styles.equal}>
            {op.text}
          </Text>
        );
      })}
    </Text>
  );
}

const styles = StyleSheet.create({
  base: {
    fontSize: 15,
    lineHeight: 26,
    color: colors.textPrimary,
  },
  equal: {
    color: colors.textSecondary,
  },
  delete: {
    backgroundColor: colors.diffDeleteBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.danger,
    textDecorationLine: 'line-through',
    color: colors.textPrimary,
  },
  insert: {
    backgroundColor: colors.diffInsertBg,
    borderLeftWidth: 3,
    borderLeftColor: colors.accentGreen,
    color: colors.textPrimary,
  },
});
