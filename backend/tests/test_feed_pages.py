"""S2-01: the feed page contract (backend/docs/feed-pagination.md).

MemberFeedPageTests cover S2-02 (/posts) and OwnerPageTests cover S2-03
(/posts/mine). Both are built, so no expectedFailure marks remain.
"""

import base64
from datetime import datetime, timedelta, timezone
import unittest

from app import models
from tests.base import ApiTestCase

BASE_TIME = datetime(2026, 12, 1, tzinfo=timezone.utc)
PASSWORD = "long-test-password"


class FeedFixture(ApiTestCase):
    """Deterministic feed: 60 published posts and 25 drafts.

    alice: 45 published, 23 drafts (the S2-03 case). bobby: 10 published,
    2 drafts. Legacy posts without an author: 5 published. Every three consecutive posts
    share one created_at, so ordering must fall back to the ID tie-breaker.
    """

    def setUp(self):
        super().setUp()
        self.headers = {}
        self.user_ids = {}
        for name in ("alice", "bobby"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.assertEqual(response.status_code, 201, response.text)
            self.user_ids[name] = response.json()["id"]
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

        plan = (
            [("alice", True)] * 45 + [("alice", False)] * 23
            + [("bobby", True)] * 10 + [("bobby", False)] * 2
            + [(None, True)] * 5
        )
        # Interleave authors so ID order differs from author grouping.
        plan = plan[0::3] + plan[1::3] + plan[2::3]
        with self.session_factory() as session:
            for index, (author, published) in enumerate(plan):
                session.add(models.Post(
                    title=f"Post {index}",
                    content=f"Body {index}",
                    published=published,
                    author_id=self.user_ids[author] if author else None,
                    # Older timestamps get higher IDs, so ID order alone can't reproduce feed order.
                    # Sub-second steps catch a cursor that drops microseconds (Postgres now() keeps them).
                    created_at=BASE_TIME - timedelta(microseconds=123_457 * (index // 3)),
                ))
            session.commit()
            rows = session.query(models.Post).all()
            order = sorted(rows, key=lambda post: (post.created_at, post.id), reverse=True)
            self.published_ids = [post.id for post in order if post.published]
            self.draft_ids = {
                name: [p.id for p in order if not p.published and p.author_id == uid]
                for name, uid in self.user_ids.items()
            }
            self.own_published_ids = {
                name: [p.id for p in order if p.published and p.author_id == uid]
                for name, uid in self.user_ids.items()
            }
            self.own_ids = {
                name: [p.id for p in order if p.author_id == uid]
                for name, uid in self.user_ids.items()
            }

    def page(self, path="/posts", user="bobby", **params):
        return self.client.get(path, params=params, headers=self.headers[user])

    def check_limits_rejected(self, path):
        for limit in ("0", "51", "-1", "ten"):
            with self.subTest(limit=limit):
                self.assertEqual(self.page(path, limit=limit).status_code, 422)

    def check_cursors_rejected(self, path):
        # A well-formed cursor whose date falls outside the calendar once it is converted to UTC.
        too_late = base64.urlsafe_b64encode(b"9999-12-31T23:59:59-23:59|1").decode().rstrip("=")
        for cursor in ("", "garbage", "eyJ0IjoxfQ", "a" * 500, too_late):
            with self.subTest(cursor=cursor):
                self.assertEqual(self.page(path, cursor=cursor).status_code, 422)

    def check_pages_by_default(self, path):
        # A plain request returns one page, never the whole list.
        plain = self.page(path, "alice").json()
        self.assertEqual(len(plain["items"]), 20)
        self.assertIsNotNone(plain["next_cursor"])
        # The Sprint 2 paged flag is gone; like any unknown parameter it changes nothing.
        self.assertEqual(self.page(path, "alice", paged="false").json(), plain)

    def walk(self, path="/posts", user="bobby", **params):
        """Follow next_cursor to the end; return the page sizes and every item ID."""
        sizes, ids, cursor = [], [], None
        for _ in range(20):
            query = dict(params, **({"cursor": cursor} if cursor else {}))
            response = self.page(path, user, **query)
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertLessEqual({"items", "next_cursor"}, set(body))
            sizes.append(len(body["items"]))
            ids += [item["id"] for item in body["items"]]
            cursor = body["next_cursor"]
            if cursor is None:
                return sizes, ids
        self.fail("next_cursor never ended")


class FixtureTests(FeedFixture):
    def test_fixture_has_ties_drafts_and_legacy_posts(self):
        self.assertEqual(len(self.published_ids), 60)
        self.assertEqual(len(self.own_published_ids["alice"]), 45)
        self.assertEqual(len(self.draft_ids["alice"]), 23)
        with self.session_factory() as session:
            self.assertEqual(session.query(models.Post).filter(models.Post.author_id.is_(None)).count(), 5)
            stamps = dict(session.query(models.Post.id, models.Post.created_at))
        # Ties straddle both default page boundaries, so a cursor without the ID tie-breaker fails.
        for boundary in (20, 40):
            self.assertEqual(stamps[self.published_ids[boundary - 1]], stamps[self.published_ids[boundary]])
        # An ID-only cursor must fail: newest-first by ID differs from feed order.
        self.assertNotEqual(sorted(self.published_ids, reverse=True), self.published_ids)


class MemberFeedPageTests(FeedFixture):
    def test_default_pages_are_20_in_feed_order(self):
        sizes, ids = self.walk()
        self.assertEqual(sizes, [20, 20, 20])
        self.assertEqual(ids, self.published_ids)

    def test_limit_is_honoured_up_to_50(self):
        self.assertEqual(self.walk(limit=7)[0], [7] * 8 + [4])
        self.assertEqual(self.walk(limit=50)[0], [50, 10])

    def test_out_of_range_limits_are_rejected(self):
        self.check_limits_rejected("/posts")

    def test_invalid_cursors_are_rejected(self):
        self.check_cursors_rejected("/posts")

    def test_lists_are_paged_by_default(self):
        self.check_pages_by_default("/posts")

    def test_every_post_appears_once_despite_an_insert_between_pages(self):
        first = self.page().json()
        created = self.client.post(
            "/posts", json={"title": "New", "content": "Fresh", "published": True},
            headers=self.headers["alice"],
        )
        self.assertEqual(created.status_code, 201, created.text)
        _, rest = self.walk(cursor=first["next_cursor"])
        ids = [item["id"] for item in first["items"]] + rest
        self.assertEqual(ids, self.published_ids)
        # The new post shows up after a refresh, on the first page.
        self.assertEqual(self.page().json()["items"][0]["id"], created.json()["data"]["id"])

    def test_posts_created_through_the_api_in_one_second_page_correctly(self):
        new_ids = []
        for index in range(3):
            created = self.client.post(
                "/posts", json={"title": f"Quick {index}", "content": "Fast", "published": True},
                headers=self.headers["alice"],
            )
            self.assertEqual(created.status_code, 201, created.text)
            new_ids.insert(0, created.json()["data"]["id"])
        # The first cursor lands on a post the API created, not on a fixture timestamp.
        first = self.page(limit="2").json()
        second = self.page(limit="2", cursor=first["next_cursor"]).json()
        ids = [item["id"] for item in first["items"] + second["items"]]
        self.assertEqual(ids, new_ids + self.published_ids[:1])

    def test_member_pages_never_include_drafts(self):
        _, ids = self.walk(user="alice")
        drafts = set(self.draft_ids["alice"]) | set(self.draft_ids["bobby"])
        self.assertFalse(drafts & set(ids))
        self.assertEqual(len(ids), 60)

    def test_guests_cannot_page(self):
        response = self.client.get("/posts")
        self.assertEqual(response.status_code, 401)


class OwnerPageTests(FeedFixture):
    def test_owner_out_of_range_limits_are_rejected(self):
        self.check_limits_rejected("/posts/mine")

    def test_owner_invalid_cursors_are_rejected(self):
        self.check_cursors_rejected("/posts/mine")

    def test_owner_lists_are_paged_by_default(self):
        self.check_pages_by_default("/posts/mine")

    def test_owner_draft_pages_list_all_their_drafts(self):
        sizes, ids = self.walk("/posts/mine", user="alice", published="false")
        self.assertEqual(sizes, [20, 3])
        self.assertEqual(ids, self.draft_ids["alice"])

    def test_owner_pages_without_a_filter_mix_drafts_and_published(self):
        # The account page lists everything the owner wrote, with no published filter.
        sizes, ids = self.walk("/posts/mine", user="alice")
        self.assertEqual(sizes, [20, 20, 20, 8])
        self.assertEqual(ids, self.own_ids["alice"])

    def test_owner_published_pages_are_20_20_5(self):
        sizes, ids = self.walk("/posts/mine", user="alice", published="true")
        self.assertEqual(sizes, [20, 20, 5])
        self.assertEqual(ids, self.own_published_ids["alice"])

    def test_owner_pages_report_both_totals_for_every_filter(self):
        for published in ("true", "false", None):
            params = {} if published is None else {"published": published}
            with self.subTest(published=published):
                body = self.page("/posts/mine", user="alice", **params).json()
                self.assertEqual((body["published_total"], body["draft_total"]), (45, 23))
        bobby = self.page("/posts/mine", user="bobby").json()
        self.assertEqual((bobby["published_total"], bobby["draft_total"]), (10, 2))

    def test_a_reused_cursor_never_reveals_another_members_drafts(self):
        alice_first = self.page("/posts/mine", user="alice", published="false").json()
        stolen = self.page("/posts/mine", user="bobby", published="false", cursor=alice_first["next_cursor"])
        self.assertEqual(stolen.status_code, 200, stolen.text)
        ids = {item["id"] for item in stolen.json()["items"]}
        self.assertFalse(ids & set(self.draft_ids["alice"]))
        body = stolen.json()
        self.assertEqual((body["published_total"], body["draft_total"]), (10, 2))
    def test_a_drafts_cursor_reused_on_the_member_feed_shows_no_drafts(self):
        alice_first = self.page("/posts/mine", user="alice", published="false").json()
        _, ids = self.walk(user="bobby", cursor=alice_first["next_cursor"])
        drafts = set(self.draft_ids["alice"]) | set(self.draft_ids["bobby"])
        self.assertFalse(drafts & set(ids))


class FeedQueryTests(FeedFixture):
    """A feed read sends one page in five statements, however many posts, likes or comments exist."""

    def test_first_page_sends_20_posts_in_six_statements(self):
        from sqlalchemy import event

        with self.session_factory() as session:
            # Likes and comments from both members on every post, so a per-post query would show up.
            session.add_all(
                models.Like(user_id=uid, post_id=pid)
                for uid in self.user_ids.values() for pid in self.published_ids
            )
            session.add_all(
                models.Comment(post_id=pid, author_id=uid, content="Hi", client_id=f"seed-{uid}-{pid}")
                for uid in self.user_ids.values() for pid in self.published_ids
            )
            session.commit()

        statements = []
        listener = lambda *args: statements.append(args[2])  # noqa: E731
        response = None
        event.listen(self.engine, "before_cursor_execute", listener)
        try:
            response = self.client.get("/posts", headers=self.headers["bobby"])
        finally:
            event.remove(self.engine, "before_cursor_execute", listener)
        posts = [s for s in statements if "FROM posts" in s]
        items = response.json()["items"]
        self.assertEqual(len(items), 20)
        self.assertTrue(all(item["like_count"] == 2 and item["liked_by_me"] for item in items))
        self.assertTrue(all(item["comment_count"] == 2 for item in items))
        # Auth's user lookup, one posts query, one batched author load, grouped like and comment counts, photos.
        self.assertEqual(len(posts), 1)
        self.assertEqual(len(statements), 6)


if __name__ == "__main__":
    unittest.main()


class ProfileTests(FeedFixture):
    """S4-01: read-only profiles show published posts only, never email or drafts."""

    def test_profile_shows_username_and_published_count_only(self):
        response = self.page("/users/ALICE")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {
            "username": "alice", "picture_id": None, "post_count": 45,
            "follower_count": 0, "following_count": 0, "followed_by_me": False, "follows_me": False,
            "is_private": False, "requested_by_me": False,
        })
        self.assertNotIn("alice@example.com", response.text)

    def test_profile_posts_page_through_published_posts_even_for_the_author(self):
        for viewer in ("bobby", "alice"):
            seen, cursor = [], None
            while True:
                params = {"cursor": cursor} if cursor else {}
                body = self.page("/users/alice/posts", user=viewer, **params).json()
                self.assertLessEqual(len(body["items"]), 20)
                seen += [post["id"] for post in body["items"]]
                cursor = body["next_cursor"]
                if cursor is None:
                    break
            self.assertEqual(seen, self.own_published_ids["alice"])

    def test_unknown_or_invalid_usernames_and_guests_are_rejected(self):
        self.assertEqual(self.page("/users/nobody").status_code, 404)
        self.assertEqual(self.page("/users/nobody/posts").status_code, 404)
        self.assertEqual(self.page("/users/bad-name").status_code, 422)
        self.assertEqual(self.client.get("/users/alice").status_code, 401)
        self.assertEqual(self.client.get("/users/alice/posts").status_code, 401)
        self.check_limits_rejected("/users/alice/posts")
