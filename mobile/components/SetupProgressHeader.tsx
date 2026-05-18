import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import { COLORS } from '../config';

const ACCENT = COLORS.splash;

type Props = {
  currentStep: 3;
};

export function SetupProgressHeader({ currentStep }: Props) {
  return (
    <View style={styles.wrap}>
      <Text style={styles.stepLabel}>Step {currentStep} of 3</Text>
      <View style={styles.row}>
        <StepDot done label="Account" />
        <View style={styles.line} />
        <StepDot done label="Payment" />
        <View style={styles.line} />
        <StepDot active label="Portfolio" />
      </View>
    </View>
  );
}

function StepDot({
  done,
  active,
  label,
}: {
  done?: boolean;
  active?: boolean;
  label: string;
}) {
  return (
    <View style={styles.stepCol}>
      <View
        style={[
          styles.circle,
          done && styles.circleDone,
          active && styles.circleActive,
        ]}
      >
        {done ? (
          <Ionicons name="checkmark" size={16} color={COLORS.white} />
        ) : (
          <View style={[styles.innerDot, active && styles.innerDotActive]} />
        )}
      </View>
      <Text style={[styles.stepName, active && styles.stepNameActive]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { paddingTop: 8, paddingBottom: 24 },
  stepLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: COLORS.gray600,
    textAlign: 'center',
    marginBottom: 16,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center' },
  stepCol: { alignItems: 'center', width: 72 },
  circle: {
    width: 32,
    height: 32,
    borderRadius: 16,
    borderWidth: 2,
    borderColor: COLORS.gray200,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: COLORS.white,
  },
  circleDone: { backgroundColor: ACCENT, borderColor: ACCENT },
  circleActive: { borderColor: ACCENT, borderWidth: 3 },
  innerDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: COLORS.gray200,
  },
  innerDotActive: { backgroundColor: ACCENT },
  stepName: { fontSize: 11, color: COLORS.gray600, marginTop: 6, textAlign: 'center' },
  stepNameActive: { color: ACCENT, fontWeight: '700' },
  line: { width: 28, height: 2, backgroundColor: ACCENT, marginBottom: 18, opacity: 0.35 },
});
