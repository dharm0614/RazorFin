# RazorFin Mobile (Expo)

React Native app for RazorFin — connects to the Phase 8 FastAPI backend.

## Setup

1. Start the backend API (from repo root):

```bash
source venv/bin/activate
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

2. Update `config.ts` — for a **physical device** with Expo Go, set `API_BASE_URL` to your Mac's LAN IP:

```ts
export const API_BASE_URL = 'http://192.168.x.x:8000';
```

3. Install and run:

```bash
cd mobile
npm install --legacy-peer-deps
npx expo start
```

Scan the QR code with **Expo Go** (iOS/Android).
