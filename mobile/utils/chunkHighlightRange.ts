/**
 * Map document sentence offsets onto a chunk string.
 * Python twin: backend/app/rag/highlight_span.py (chunk_highlight_range).
 */
export type ChunkHighlightRange = { start: number; end: number };

export function chunkHighlightRange(args: {
  textLength: number;
  chunkCharStart: number | null | undefined;
  chunkCharEnd: number | null | undefined;
  sentenceCharStart: number;
  sentenceCharEnd: number;
}): ChunkHighlightRange | null {
  const { textLength, sentenceCharStart, sentenceCharEnd } = args;
  if (textLength <= 0) return null;
  const docStart = args.chunkCharStart ?? 0;
  const docEnd = args.chunkCharEnd ?? docStart + textLength;
  const overlapStart = Math.max(sentenceCharStart, docStart);
  const overlapEnd = Math.min(sentenceCharEnd, docEnd);
  if (overlapEnd <= overlapStart) return null;
  const start = Math.max(0, Math.min(overlapStart - docStart, textLength));
  const end = Math.max(start, Math.min(overlapEnd - docStart, textLength));
  if (end <= start) return null;
  return { start, end };
}
