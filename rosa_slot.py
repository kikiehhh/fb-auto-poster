"""Resolve Rosa's scheduled slot without using the worker's delayed wall clock."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Makassar")
# Existing cron expressions in .github/workflows/post.yml, represented in WITA.
CRONS = {
    "43 22 * * *": (6, 43),
    "13 1 * * *": (9, 13),
    "43 11 * * *": (19, 43),
    "13 14 * * *": (22, 13),
}


def slot_key(value: datetime) -> str:
    local = value.astimezone(ZONE)
    if 5 <= local.hour < 16:
        return f"{local.date()}-pagi"
    date = local.date() if local.hour >= 16 else local.date() - timedelta(days=1)
    return f"{date}-malam"


def scheduled_anchor(cron: str, created_at: str, now: datetime) -> datetime:
    """Return the inferred intended cron occurrence, or reject stale/ambiguous runs.

    GitHub REST created_at is run creation, not a guaranteed original cron timestamp.
    Reject when creation or execution has already crossed the occurrence's slot.
    An event delayed a whole day before creation is indistinguishable from a new event;
    the same-slot ledger guard still prevents a duplicate.
    """
    if cron not in CRONS or not created_at or now.tzinfo is None:
        raise ValueError("missing or unknown schedule metadata")
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("run creation timestamp is missing a timezone")
    created = created.astimezone(ZONE)
    now = now.astimezone(ZONE)
    if created > now:
        raise ValueError("run creation timestamp is in the future")
    hour, minute = CRONS[cron]
    anchor = created.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if created < anchor:
        anchor -= timedelta(days=1)
    if slot_key(anchor) != slot_key(created) or slot_key(anchor) != slot_key(now):
        raise ValueError(f"stale/ambiguous cron: intended={slot_key(anchor)} "
                         f"created={slot_key(created)} actual={slot_key(now)}")
    return anchor
