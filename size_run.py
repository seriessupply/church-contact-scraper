"""Size the nightly scrape to sending capacity (Dec 4, 2026). Prints GitHub step outputs: limit, minutes, workers, upload, tiers.

Asks the Series Supply list manager how many youth pastors are waiting unsent in Instantly and how many new ones the
warmed inboxes start per day. Keeps ~7 days queued. Manual workflow inputs always win. If the check fails, falls back
to the old fixed night (75 A, 60 min, 300 upload) so a Supabase hiccup never stops the scraper.
"""
import os

import requests

URL = "https://ykhpapnkprtlgczdawse.supabase.co/functions/v1/list-manager"
IMPORT = "https://ykhpapnkprtlgczdawse.supabase.co/functions/v1/instantly-import"
A_PER_HOUR = 215          # measured Dec 3, 2026 (500-A run)


def main():
    limit, minutes, workers, upload, tiers = 75, 60, 16, 300, "A"
    try:
        r = requests.get(URL, params={"key": os.environ["CRM_EXPORT_KEY"], "only": "capacity"}, timeout=60)
        c = r.json()
        need = int(c["need"])
        upload = min(1000, need)
        limit = min(600, max(75, need))
        minutes = min(330, max(60, round(limit / A_PER_HOUR * 60 * 1.3)))
        workers = 24 if limit > 200 else 16
        print(f"capacity: backlog {c['backlog']}, {c['daily_new']} new/day, need {need}", file=__import__('sys').stderr)
        # which tiers instantly-import will take tonight (B and C stay off until Kash switches them on in Supabase)
        for t in "BC":
            d = requests.post(IMPORT, json={"key": os.environ["CRM_EXPORT_KEY"], "tier": t, "dry": True,
                                            "leads": [{"email": "probe@example.invalid"}]}, timeout=60)
            if d.status_code == 200:
                tiers += t
    except Exception as e:  # noqa: BLE001
        print(f"capacity check failed, using the fixed night: {e}", file=__import__('sys').stderr)
    if int(os.environ.get("IN_LIMIT") or 0):
        limit = int(os.environ["IN_LIMIT"])
        upload = max(upload, limit)
    if os.environ.get("IN_MIN"):
        minutes = int(os.environ["IN_MIN"])
    if os.environ.get("IN_WORKERS"):
        workers = int(os.environ["IN_WORKERS"])
    print(f"limit={limit}\nminutes={minutes}\nworkers={workers}\nupload={upload}\ntiers={tiers}")


if __name__ == "__main__":
    main()
