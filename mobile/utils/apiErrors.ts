import axios from 'axios';

/** User-facing message from an API or network error. */
export function formatApiError(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    if (err.code === 'ECONNABORTED' || err.message.toLowerCase().includes('timeout')) {
      return 'This is taking longer than usual. Please try again in a moment.';
    }
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string' && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (typeof first === 'object' && first && 'msg' in first) {
        return String((first as { msg: string }).msg);
      }
    }
    if (err.response?.status === 503) {
      return 'Analysis is taking too long. Please try again in a moment.';
    }
    if (err.response?.status === 500) {
      return 'Something went wrong on our servers. Please try again.';
    }
    if (!err.response) {
      return 'Network error. Check your connection and try again.';
    }
  }
  if (err instanceof Error && err.message.trim()) {
    return err.message;
  }
  return fallback;
}
