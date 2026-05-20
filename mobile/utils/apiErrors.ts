import axios from 'axios';

export function formatApiError(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return 'Cannot reach the server. Check that the backend is running and your phone is on the same Wi‑Fi as your computer.';
    }
    const detail = error.response.data?.detail;
    if (typeof detail === 'string' && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) => {
          if (typeof item === 'object' && item && 'msg' in item) {
            return String((item as { msg: string }).msg);
          }
          return null;
        })
        .filter(Boolean);
      if (messages.length) {
        return messages.join('\n');
      }
    }
    if (error.response.status === 409) {
      return 'Email already registered';
    }
    if (error.response.status === 401) {
      return 'Invalid email or password';
    }
    if (error.response.status === 502) {
      return 'Payment service error. Try again in a moment.';
    }
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

export function isApiStatus(error: unknown, status: number): boolean {
  return axios.isAxiosError(error) && error.response?.status === status;
}

export function isEmailAlreadyRegisteredError(error: unknown): boolean {
  if (isApiStatus(error, 409)) {
    return true;
  }
  const message = formatApiError(error, '').toLowerCase();
  return (
    message.includes('already exists') ||
    message.includes('duplicate') ||
    message.includes('email already registered')
  );
}
