export function timeAgo(iso: string | null): string {
  if (!iso) return '';
  const then = new Date(iso).getTime();
  const now = Date.now();
  const sec = Math.floor((now - then) / 1000);
  if (sec < 60) return `${sec} seconds ago`;
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min} minute${min === 1 ? '' : 's'} ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr} hour${hr === 1 ? '' : 's'} ago`;
  const days = Math.floor(hr / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

export function greetingName(email: string): string {
  const local = email.split('@')[0] ?? email;
  const first = local.split(/[._-]/)[0];
  return first.charAt(0).toUpperCase() + first.slice(1);
}

export function displayFirstName(
  firstName: string | null | undefined,
  email: string
): string {
  if (firstName?.trim()) {
    return firstName.trim();
  }
  return greetingName(email);
}

export function timeOfDayGreeting(): string {
  const h = new Date().getHours();
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

export function healthColor(score: number | null): string {
  if (score == null) return '#999';
  if (score > 70) return '#22c55e';
  if (score >= 50) return '#eab308';
  return '#ef4444';
}
