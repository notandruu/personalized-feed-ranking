"""
Locust load test for the personalized feed ranking Java API.

User classes:
  FeedReadUser   — 100% GET /feed
  EventWriteUser — 100% POST /events
  MixedWorkloadUser — 80% GET /feed, 20% POST /events
"""

import random
import uuid

from locust import HttpUser, between, task

NUM_USERS = 10_000
NUM_CONTENT = 50_000

EVENT_TYPES = ["VIEW", "LIKE", "COMMENT", "SHARE", "HIDE", "SKIP"]
EVENT_WEIGHTS = [0.50, 0.15, 0.08, 0.07, 0.10, 0.10]


def random_user_id() -> int:
    return random.randint(1, NUM_USERS)


def random_content_id() -> int:
    return random.randint(1, NUM_CONTENT)


def random_event_type() -> str:
    return random.choices(EVENT_TYPES, weights=EVENT_WEIGHTS, k=1)[0]


class FeedReadUser(HttpUser):
    """Simulates users reading their personalized feed."""

    wait_time = between(0.1, 0.5)

    @task
    def get_feed(self):
        user_id = random_user_id()
        limit = random.choice([10, 20, 20, 20, 50])
        with self.client.get(
            f"/feed?user_id={user_id}&limit={limit}",
            name="/feed",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                data = resp.json()
                if "items" in data:
                    resp.success()
                else:
                    resp.failure(f"Missing 'items' in response: {resp.text[:200]}")
            else:
                resp.failure(f"HTTP {resp.status_code}")


class EventWriteUser(HttpUser):
    """Simulates users producing interaction events."""

    wait_time = between(0.05, 0.3)

    @task
    def post_event(self):
        payload = {
            "user_id": random_user_id(),
            "content_id": random_content_id(),
            "event_type": random_event_type(),
        }
        with self.client.post(
            "/events",
            json=payload,
            name="/events",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 202):
                resp.success()
            else:
                resp.failure(f"HTTP {resp.status_code}: {resp.text[:100]}")


class MixedWorkloadUser(HttpUser):
    """80% feed reads, 20% event writes."""

    wait_time = between(0.1, 0.4)

    @task(8)
    def get_feed(self):
        user_id = random_user_id()
        with self.client.get(
            f"/feed?user_id={user_id}&limit=20",
            name="/feed",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"HTTP {resp.status_code}")

    @task(2)
    def post_event(self):
        payload = {
            "user_id": random_user_id(),
            "content_id": random_content_id(),
            "event_type": random_event_type(),
        }
        with self.client.post(
            "/events",
            json=payload,
            name="/events",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 202):
                resp.success()
            else:
                resp.failure(f"HTTP {resp.status_code}: {resp.text[:100]}")
