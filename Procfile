# Railway / Heroku-style process definitions.
# Create two services in Railway and assign each process type to one service.

web: uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}
live-poller: python -m backend.workers.polling.live_poller
