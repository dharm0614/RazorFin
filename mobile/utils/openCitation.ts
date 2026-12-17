import { Alert } from 'react-native';

import { citations } from '../api/client';
import type { Receipt } from '../api/types';
import { navigationRef } from '../navigation/navigationRef';

export type CitationNavParams = {
  sourceId: string;
  sectionName: string;
  ticker: string;
  /** @deprecated Resolution is server-side; kept for API compatibility */
  preferTranscript?: boolean;
  sentenceCharStart?: number;
  sentenceCharEnd?: number;
};

type StackNavigator = {
  navigate: (screen: string, params: object) => void;
  getState: () => { routeNames: string[] };
};

function normalizeSection(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
}

/**
 * Sentence offsets for the receipt that matches a [[CITE:id:section]] chip.
 * Returns null when no receipt carries a usable range. Callers must not invent one.
 */
export function sentenceOffsetsForCitation(
  receipts: Receipt[] | undefined,
  sourceId: string,
  sectionName: string,
  nearbyText?: string
): { sentenceCharStart: number; sentenceCharEnd: number } | null {
  if (!receipts?.length || !sourceId) return null;
  const withOffsets = receipts.filter(
    (receipt) =>
      (receipt.chunk_id === sourceId ||
        receipt.filing_id === sourceId ||
        receipt.transcript_id === sourceId) &&
      typeof receipt.sentence_char_start === 'number' &&
      typeof receipt.sentence_char_end === 'number' &&
      receipt.sentence_char_end > receipt.sentence_char_start
  );
  if (!withOffsets.length) return null;

  const exactChunk = withOffsets.filter((receipt) => receipt.chunk_id === sourceId);
  const pool = exactChunk.length ? exactChunk : withOffsets;
  const needle = normalizeSection(sectionName);
  const sectionHits = needle
    ? pool.filter((receipt) => {
        const section = normalizeSection(receipt.section_name || '');
        if (!section) return false;
        return section.includes(needle) || needle.includes(section);
      })
    : [];
  const narrowed = sectionHits.length ? sectionHits : pool;

  let hit = narrowed[0];
  if (nearbyText && narrowed.length > 1) {
    const haystack = nearbyText.toLowerCase();
    let best: Receipt | undefined;
    let bestIdx = -1;
    for (const receipt of narrowed) {
      const probe = (receipt.sentence_text || '').trim().toLowerCase().slice(0, 80);
      if (probe.length < 12) continue;
      const idx = haystack.lastIndexOf(probe);
      if (idx > bestIdx) {
        bestIdx = idx;
        best = receipt;
      }
    }
    if (best) hit = best;
  }

  return {
    sentenceCharStart: hit.sentence_char_start,
    sentenceCharEnd: hit.sentence_char_end,
  };
}

function navigateToSource(
  content: Awaited<ReturnType<typeof citations.getContent>>,
  sectionName: string,
  ticker: string,
  sentenceCharStart: number | undefined,
  sentenceCharEnd: number | undefined,
  stackNav?: StackNavigator
) {
  const resolvedTicker = content.ticker || ticker;
  const sentence =
    typeof sentenceCharStart === 'number' &&
    typeof sentenceCharEnd === 'number' &&
    sentenceCharEnd > sentenceCharStart
      ? { sentenceCharStart, sentenceCharEnd }
      : {};

  if (content.source_type === 'transcript') {
    const params = {
      ticker: resolvedTicker,
      transcriptId: content.transcript_id,
      highlightSection: content.highlight_section ?? sectionName,
      ...sentence,
    };
    if (stackNav && (stackNav.getState().routeNames as string[]).includes('TranscriptDetail')) {
      stackNav.navigate('TranscriptDetail', params);
      return;
    }
    if (!navigationRef.isReady()) return;
    navigationRef.navigate('Main', {
      screen: 'Home',
      params: { screen: 'TranscriptDetail', params },
    });
    return;
  }

  const params = {
    ticker: resolvedTicker,
    filingId: content.filing_id,
    highlight: (content.highlight_section ?? sectionName).replace(/_/g, ' '),
    ...sentence,
  };
  if (stackNav && (stackNav.getState().routeNames as string[]).includes('FilingDetail')) {
    stackNav.navigate('FilingDetail', params);
    return;
  }
  if (!navigationRef.isReady()) return;
  navigationRef.navigate('Main', {
    screen: 'Home',
    params: { screen: 'FilingDetail', params },
  });
}

/**
 * Open filing or transcript source for a citation / receipt.
 */
export async function openCitationSource({
  sourceId,
  sectionName,
  ticker,
  stackNav,
  sentenceCharStart,
  sentenceCharEnd,
}: CitationNavParams & { stackNav?: StackNavigator }): Promise<boolean> {
  try {
    const content = await citations.getContent(sourceId, sectionName);
    navigateToSource(
      content,
      sectionName,
      ticker,
      sentenceCharStart,
      sentenceCharEnd,
      stackNav
    );
    return true;
  } catch {
    Alert.alert(
      'Source unavailable',
      'This source document could not be loaded. The underlying filing or transcript may not be in our database yet.'
    );
    return false;
  }
}
