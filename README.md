# SafeWaters Service Alerts

Standalone monitoring and failure-notification service for SafeWaters systemd
units.

## What it does

When a SafeWaters systemd unit enters the failed state, this project:

1. Reads the unit's `systemctl status`.
2. Reads its latest journal entries.
3. Sends an email through Microsoft Graph.
4. Optionally sends a Discord webhook notification.
5. Records a structured failure event in Supabase.

## Manual test

Test the Python script without deliberately failing a service:

```bash
cd /home/ubuntu/SafeWaters/SafeWaters_ServiceAlerts
source .venv/bin/activate
python notify_service_failure.py safewaters-risk-scoring.service
```

Test the systemd template directly:

```bash
sudo systemctl start \
  safewaters-service-alert@safewaters-risk-scoring.service.service
```

View logs:

```bash
sudo journalctl \
  -u safewaters-service-alert@safewaters-risk-scoring.service.service \
  -n 100 --no-pager
```

## Important permissions

The alert service runs as `ubuntu`. That user must be able to read systemd
status and journal output. On Ubuntu, add it to the journal-reading group if
required:

```bash
sudo usermod -aG systemd-journal ubuntu
```

Log out and reconnect after changing group membership.
