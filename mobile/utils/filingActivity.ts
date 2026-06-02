export type FilingActivityStatus = 'loading' | 'no_changes' | 'changes' | 'unavailable';

export const FILING_DOT_COLORS = {
  no_changes: '#00D26A',
  changes: '#FFB800',
  loading: '#8B8FA8',
  unavailable: '#8B8FA8',
} as const;

export const UNREAD_BADGE_COLOR = '#3b82f6';

export function filingActivityStatus(
  lastFilingDate: string | null | undefined,
  buildStatus: string | null | undefined,
  materialChangesDetected: boolean,
  dataStatus?: string | null
): FilingActivityStatus {
  if (dataStatus === 'unavailable') {
    return 'unavailable';
  }
  if (
    dataStatus === 'fetching' ||
    dataStatus === 'pending' ||
    buildStatus === 'building' ||
    !lastFilingDate
  ) {
    return 'loading';
  }
  if (materialChangesDetected) {
    return 'changes';
  }
  return 'no_changes';
}

export function filingActivityLabel(status: FilingActivityStatus): string {
  switch (status) {
    case 'no_changes':
      return 'No new changes detected';
    case 'changes':
      return 'Changes detected';
    case 'unavailable':
      return 'No SEC filings available';
    default:
      return 'Loading filing data';
  }
}

export function filingActivityDotColor(status: FilingActivityStatus): string {
  return FILING_DOT_COLORS[status];
}

export function formatFilingSubtext(
  filingType: string | null | undefined,
  filedAt: string | null | undefined
): string {
  if (!filedAt) return '';
  const d = new Date(filedAt);
  if (Number.isNaN(d.getTime())) return filingType ?? '';
  const datePart = d.toLocaleDateString(undefined, {
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  });
  if (filingType) {
    return `${filingType} · ${datePart}`;
  }
  return datePart;
}
