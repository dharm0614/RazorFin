import { Alert } from 'react-native';

import { citations } from '../api/client';
import { navigationRef } from '../navigation/navigationRef';

export type CitationNavParams = {
  sourceId: string;
  sectionName: string;
  ticker: string;
  /** @deprecated Resolution is server-side; kept for API compatibility */
  preferTranscript?: boolean;
};

type StackNavigator = {
  navigate: (screen: string, params: object) => void;
  getState: () => { routeNames: string[] };
};

function navigateToSource(
  content: Awaited<ReturnType<typeof citations.getContent>>,
  sectionName: string,
  ticker: string,
  stackNav?: StackNavigator
) {
  const resolvedTicker = content.ticker || ticker;

  if (content.source_type === 'transcript') {
    const params = {
      ticker: resolvedTicker,
      transcriptId: content.transcript_id,
      highlightSection: content.highlight_section ?? sectionName,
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
}: CitationNavParams & { stackNav?: StackNavigator }): Promise<boolean> {
  try {
    const content = await citations.getContent(sourceId, sectionName);
    navigateToSource(content, sectionName, ticker, stackNav);
    return true;
  } catch {
    Alert.alert(
      'Source unavailable',
      'This source document could not be loaded. The underlying filing or transcript may not be in our database yet.'
    );
    return false;
  }
}
