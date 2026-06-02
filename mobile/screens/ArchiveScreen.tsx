import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { notes as notesApi } from '../api/client';
import type { ArchiveSummary } from '../api/types';
import { colors, radius, spacing, typography } from '../constants/theme';
import type { RootStackParamList } from '../navigation/types';

type Props = NativeStackScreenProps<RootStackParamList, 'Archive'>;

export function ArchiveScreen({ navigation }: Props) {
  const insets = useSafeAreaInsets();
  const [data, setData] = useState<ArchiveSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        setData(await notesApi.archive());
      } catch {
        setData(null);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.accentGreen} />
      </View>
    );
  }

  if (!data) {
    return (
      <View style={styles.centered}>
        <Text style={typography.body}>Could not load archive</Text>
      </View>
    );
  }

  const sinceDate = new Date(data.monitoring_since).toLocaleDateString(undefined, {
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  });

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={{ paddingBottom: insets.bottom + spacing['2xl'] }}
    >
      <View style={styles.summaryCard}>
        <Text style={styles.summaryText}>
          You have been monitoring {data.companies_monitored} companies since {sinceDate}.
          You have noted {data.notes_count} filing change
          {data.notes_count === 1 ? '' : 's'}. Your archive covers {data.archive_months}{' '}
          month{data.archive_months === 1 ? '' : 's'} of portfolio intelligence.
        </Text>
      </View>

      {data.companies.map((company) => {
        const open = expanded === company.ticker;
        return (
          <View key={company.ticker} style={styles.companyCard}>
            <TouchableOpacity
              onPress={() => setExpanded(open ? null : company.ticker)}
            >
              <Text style={styles.companyTitle}>
                {company.ticker} {open ? '▼' : '▶'}
              </Text>
            </TouchableOpacity>
            {open ? (
              <View style={styles.events}>
                {company.events.length === 0 ? null : (
                  company.events.map((event, idx) => (
                    <View key={`${event.alert_id ?? event.filing_id}-${idx}`} style={styles.eventRow}>
                      <Text style={styles.eventSummary}>{event.summary}</Text>
                      <Text style={styles.eventMeta}>
                        {event.filing_type ?? 'Filing'} ·{' '}
                        {event.filed_at
                          ? new Date(event.filed_at).toLocaleDateString()
                          : '—'}
                      </Text>
                      {event.note ? (
                        <Text style={styles.noteText}>{event.note.note_text}</Text>
                      ) : null}
                    </View>
                  ))
                )}
              </View>
            ) : null}
          </View>
        );
      })}

      <Text style={styles.disclaimer}>
        Your archive and notes are preserved for 90 days if you cancel your subscription.
      </Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background, padding: spacing.base },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: colors.background },
  summaryCard: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.base,
    borderWidth: 1,
    borderColor: colors.border,
  },
  summaryText: { fontSize: 15, lineHeight: 22, color: colors.textPrimary },
  companyCard: {
    backgroundColor: colors.cardBackground,
    borderRadius: radius.lg,
    padding: spacing.base,
    marginBottom: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  companyTitle: { fontWeight: '700', fontSize: 16, color: colors.textPrimary },
  events: { marginTop: spacing.sm },
  eventRow: {
    paddingVertical: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  eventSummary: { fontSize: 14, color: colors.textPrimary, lineHeight: 20 },
  eventMeta: { fontSize: 12, color: colors.textSecondary, marginTop: 4 },
  noteText: {
    fontSize: 13,
    color: colors.accentAmber,
    marginTop: spacing.sm,
    fontStyle: 'italic',
    lineHeight: 18,
  },
  disclaimer: {
    fontSize: 11,
    color: colors.textSecondary,
    lineHeight: 16,
    marginTop: spacing.base,
    textAlign: 'center',
  },
});
