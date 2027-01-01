"""Start, stop or look at a run in the Test Runner.

uv run python -m scripts.test_run start test-1 [seconds per city minute]
uv run python -m scripts.test_run stop R-1
uv run python -m scripts.test_run show R-1
"""

import json
import sys

import httpx

from app.config import get_settings

TEAM_URL = "http://host.docker.internal:9000/events"


def main(command: str, target: str, seconds_per_minute: str = "9") -> None:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.city_key.get_secret_value()}"}
    with httpx.Client(base_url=f"{settings.city_url}/v1", headers=headers, timeout=15) as city:
        if command == "start":
            body = {
                "problem": target,
                "team_url": TEAM_URL,
                "seconds_per_minute": int(seconds_per_minute),
            }
            response = city.post("/runs", json=body)
        elif command == "stop":
            response = city.post(f"/runs/{target}/stop")
        elif command == "show":
            response = city.get(f"/runs/{target}")
        else:
            sys.exit(__doc__)
    print(response.status_code, json.dumps(response.json(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
