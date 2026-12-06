from django.conf import settings
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.test import SimpleTestCase

from .models import Post, Tag
from .rendering import render_markdown

class PostAPITest(APITestCase):
    def setUp(self) -> None:
        self.user1 = User.objects.create_user(username="tester1", password="pass12345")
        self.user2 = User.objects.create_user(username="tester2", password="pass12345")
        self.en_post = Post.objects.create(title="First", body="English body", author=self.user1, language="en", is_published=True)
        self.ta_post = Post.objects.create(title="தமிழ்", body="தமிழ் உடல்", author=self.user2, language="ta", is_published=True)

    def test_list_is_public(self):
        # Arrange
        url = reverse("post-list")
        # Act
        response = self.client.get(url)
        # Assert
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)

    def test_create_requires_login(self):
        url = reverse("post-list")
        payload = {"title": "New", "body": "New body"}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Post.objects.count(), 2)

    def test_create_when_logged_in(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-list")
        payload = {"title": "New", "body": "New body"}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Post.objects.count(), 3)

    def test_reject_post_with_no_title(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-list")
        payload = {"body": "No title but body"}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", response.data)

    def test_language_filter(self):
        url = reverse("post-list")
        payload = {"language": "ta"}

        response = self.client.get(url, payload)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["language"], "ta")

    def test_reject_delete_without_login(self):
        url = reverse("post-detail", kwargs={"slug": self.ta_post.slug})

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Post.objects.filter(pk=self.ta_post.pk).exists())

    def test_post_not_found(self):
        url = reverse("post-detail", kwargs={"slug": "does-not-exist"})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user1_can_rename_own_post(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-detail", kwargs={"slug": self.en_post.slug})
        payload = {"title": "Renamed"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.en_post.refresh_from_db()
        self.assertEqual(self.en_post.title, "Renamed")

    def test_patch_other_author_post(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-detail", kwargs={"slug": self.ta_post.slug})
        payload = {"title": "Hacked"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.ta_post.refresh_from_db()
        self.assertEqual(self.ta_post.title, "தமிழ்")

    def test_delete_own_post(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-detail", kwargs={"slug": self.en_post.slug})

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Post.objects.filter(pk=self.en_post.pk).exists())

    def test_create_sets_author_from_logged_in_user(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-list")
        payload = {"title": "Mine", "body": "text", "author": "tester2"}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        new_post = Post.objects.get(pk=response.data["id"])
        self.assertEqual(new_post.author, self.user1)

    def test_list_is_paginated(self):
        Post.objects.bulk_create(
            [
                Post(title=f"Dummy {i}", body=f"Body {i}", author=self.user1, language="en", is_published=True)
                for i in range(12)
            ]
        )
        page_size = settings.REST_FRAMEWORK["PAGE_SIZE"]
        total = Post.objects.count()
        url = reverse("post-list")

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], total)
        self.assertEqual(len(response.data["results"]), page_size)
        self.assertIsNotNone(response.data["next"])
        self.assertIsNone(response.data["previous"])

        page_two = self.client.get(url, {"page": 2})

        self.assertEqual(page_two.status_code, status.HTTP_200_OK)
        self.assertEqual(len(page_two.data["results"]), page_size)
        self.assertIsNotNone(page_two.data["previous"])


class PostDraftVisibilityTest(APITestCase):
    def setUp(self) -> None:
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.other = User.objects.create_user(username="other", password="pass12345")
        self.published = Post.objects.create(
            title="Live", body="Public body", author=self.author, is_published=True
        )
        self.draft = Post.objects.create(
            title="Draft", body="Secret body", author=self.author, is_published=False
        )

    def list_ids(self):
        url = reverse("post-list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [post["id"] for post in response.data["results"]]

    def test_anonymous_list_hides_draft(self):
        ids = self.list_ids()
        self.assertIn(self.published.pk, ids)
        self.assertNotIn(self.draft.pk, ids)

    def test_author_list_shows_own_draft(self):
        self.client.force_authenticate(user=self.author)
        self.assertIn(self.draft.pk, self.list_ids())

    def test_other_user_list_hides_draft(self):
        self.client.force_authenticate(user=self.other)
        self.assertNotIn(self.draft.pk, self.list_ids())

    def test_anonymous_cannot_open_draft_detail(self):
        url = reverse("post-detail", kwargs={"slug": self.draft.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_user_cannot_open_draft_details(self):
        self.client.force_authenticate(user=self.other)
        url = reverse("post-detail", kwargs={"slug": self.draft.slug})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_author_can_open_own_draft_detail(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.draft.slug})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_author_can_publish_draft(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.draft.slug})
        payload = {"is_published": True}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.draft.refresh_from_db()
        self.assertTrue(self.draft.is_published)

    def test_new_post_is_draft_by_default(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-list")
        payload = {"title": "New", "body": "text"}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(response.data["is_published"])


class PostSlugTest(APITestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.existing = Post.objects.create(
            title="Slug post",
            body="Slug body",
            author=self.author,
            is_published=True,
            slug="slug-post",
        )

    def create_via_api(self, **fields):
        self.client.force_authenticate(user=self.author)
        payload = {"title": "Anything", "body": "Body", **fields}
        url = reverse("post-list")
        return self.client.post(url, payload, format="json")

    def test_slug_is_generated_from_title(self):
        response = self.create_via_api(title="My first post")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["slug"], "my-first-post")

    def test_duplicate_titles_get_numeric_suffix(self):
        response = self.create_via_api(title="Slug post")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["slug"], "slug-post-2")

    def test_tamil_title_falls_back_to_post(self):
        first = self.create_via_api(title="தமிழ்")
        second = self.create_via_api(title="இடுகை")

        self.assertEqual(first.data["slug"], "post")
        self.assertEqual(second.data["slug"], "post-2")

    def test_explicit_slug_is_respected(self):
        response = self.create_via_api(title="தமிழ்", slug="tamil-intro")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["slug"], "tamil-intro")

    def test_duplicate_explicit_slug_is_rejected(self):
        response = self.create_via_api(title="Other", slug="slug-post")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("slug", response.data)
        self.assertEqual(Post.objects.count(), 1)

    def test_tamil_characters_in_slug_are_rejected(self):
        response = self.create_via_api(title="Other", slug="தமிழ்")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("slug", response.data)

    def test_editing_title_keeps_slug(self):
        post = Post.objects.create(
            title="Original title", body="Body", author=self.author, is_published=True
        )
        self.assertEqual(post.slug, "original-title")
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": post.slug})
        payload = {"title": "Totally different"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        post.refresh_from_db()
        self.assertEqual(post.title, "Totally different")
        self.assertEqual(post.slug, "original-title")


class PostLookupBySlugTest(APITestCase):
    def setUp(self) -> None:
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.published = Post.objects.create(
            title="Slug post",
            body="Slug body",
            author=self.author,
            is_published=True,
            slug="slug-post"
        )
        self.draft = Post.objects.create(
            title="Draft post",
            body="Draft body",
            author=self.author,
            is_published=False,
            slug="draft-post"
        )

    def test_post_open_at_its_slug(self):
        url = reverse("post-detail", kwargs={"slug": self.published.slug})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.published.pk)

    def test_unknown_slug_returns_404(self):
        url = reverse("post-detail", kwargs={"slug": "unknown-slug"})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_cannot_open_draft_by_slug(self):
        url = reverse("post-detail", kwargs={"slug": self.draft.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_author_can_open_own_draft_by_slug(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.draft.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["is_published"])

    def test_author_can_delete_post_by_slug(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.published.slug})
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Post.objects.filter(pk=self.published.pk).exists())
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_slug_cannot_be_changed_after_creation(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.published.slug})
        payload = {"slug": "updated-slug"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("slug", response.data)
        self.published.refresh_from_db()
        self.assertEqual(self.published.slug, "slug-post")
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        new_url = reverse("post-detail", kwargs={"slug": "updated-slug"})
        self.assertEqual(self.client.get(new_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_same_slug_is_allowed(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.published.slug})
        payload = {"title": "new title", "slug": "slug-post"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn(response.data["title"], "new title")
        self.published.refresh_from_db()
        self.assertEqual(self.published.title, "new title")
        self.assertEqual(self.published.slug, "slug-post")


class PostTagTest(APITestCase):
    def setUp(self) -> None:
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.django_tag = Tag.objects.create(name="Django", slug="django")
        self.python_tag = Tag.objects.create(name="Python", slug="python")
        self.published_tagged = Post.objects.create(
            title="Published post tagged",
            body="Published body tagged",
            author=self.author,
            is_published=True,
        )
        self.published_tagged.tags.add(self.django_tag)
        self.published_not_tagged = Post.objects.create(
            title="Published post not tagged",
            body="Published body not tagged",
            author=self.author,
            is_published=True,
        )
        self.draft_tagged = Post.objects.create(
            title="Draft post tagged",
            body="Draft body tagged",
            author=self.author,
            is_published=False,
        )
        self.draft_tagged.tags.add(self.django_tag)

    def test_tags_appear_as_slugs_in_list(self):
        url = reverse("post-list")
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        posts = {post["id"]: post for post in response.data["results"]}
        self.assertEqual(posts[self.published_tagged.pk]["tags"], ["django"])
        self.assertEqual(posts[self.published_not_tagged.pk]["tags"], [])

    def test_tag_filter_returns_only_tagged_posts(self):
        url = reverse("post-list")
        query_params = {"tag": "django"}
        response = self.client.get(url, query_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [post["id"] for post in response.data["results"]]
        self.assertEqual(ids, [self.published_tagged.pk])
        self.assertEqual(response.data["count"], 1)

    def test_unknown_tag_returns_nothing(self):
        url = reverse("post-list")
        query_params = {"tag": "unknown"}
        response = self.client.get(url, query_params)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 0)

    def test_tag_filter_hides_tagged_draft_from_anonymous(self):
        url = reverse("post-list")
        query_params = {"tag": "django"}
        response = self.client.get(url, query_params)

        ids = [post["id"] for post in response.data["results"]]
        self.assertNotIn(self.draft_tagged.pk, ids)

    def test_create_post_with_tag(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-list")
        payload = {"title": "curl post", "body": "curl body", "tags": ["python"]}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["tags"], ["python"])
        new_post = Post.objects.get(pk=response.data["id"])
        self.assertEqual(list(new_post.tags.all()), [self.python_tag])

    def test_create_post_with_unknown_tag_is_rejected(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-list")
        payload = {"title": "curl post", "body": "curl body", "tags": ["no-such-tag"]}
        count_before = Post.objects.count()

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("tags", response.data)
        self.assertEqual(Post.objects.count(), count_before)


class PostSearchTest(APITestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.published_alpha = Post.objects.create(
            title="Published alpha",
            body="Published body shared",
            author=self.author,
            language="en",
            is_published=True,
        )
        self.published_beta = Post.objects.create(
            title="Published post",
            body="Published beta body",
            author=self.author,
            language="en",
            is_published=True,
        )
        self.published_tamil = Post.objects.create(
            title="தமிழ் title",
            body="தமிழ் body shared",
            author=self.author,
            language="ta",
            is_published=True,
        )
        self.draft = Post.objects.create(
            title="draft title",
            body="draft body secret",
            author=self.author,
            is_published=False,
        )

    def search_ids(self, **params):
        url = reverse("post-list")
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [post["id"] for post in response.data["results"]]

    def test_title_match(self):
        results = self.search_ids(search="alpha")
        self.assertEqual(results, [self.published_alpha.pk])

    def test_body_match(self):
        results = self.search_ids(search="beta")
        self.assertEqual(results, [self.published_beta.pk])

    def test_search_is_case_insensitive(self):
        results = self.search_ids(search="ALPHA")
        self.assertEqual(results, [self.published_alpha.pk])

    def test_no_match_returns_nothing(self):
        results = self.search_ids(search="no-match")
        self.assertEqual(results, [])

    def test_tamil_term_finds_tamil_post(self):
        results = self.search_ids(search="தமிழ்")
        self.assertEqual(results, [self.published_tamil.pk])

    def test_search_and_language_must_both_match(self):
        results = self.search_ids(search="shared")
        self.assertCountEqual(results, [self.published_alpha.pk, self.published_tamil.pk])

        combined1 = self.search_ids(search="shared", language="ta")
        self.assertEqual(combined1, [self.published_tamil.pk])

        combined2 = self.search_ids(search="shared", language="en")
        self.assertEqual(combined2, [self.published_alpha.pk])

    def test_empty_search_returns_all_visible_posts(self):
        results = self.search_ids(search="")
        self.assertCountEqual(results, [self.published_alpha.pk, self.published_beta.pk, self.published_tamil.pk])

    def test_search_does_not_leak_draft_to_anonmyous(self):
        results = self.search_ids(search="secret")
        self.assertEqual(results, [])

    def test_author_can_find_own_draft(self):
        self.client.force_authenticate(user=self.author)
        results = self.search_ids(search="secret")

        self.assertEqual(results, [self.draft.pk])


class PostExcerptTest(APITestCase):
    def setUp(self) -> None:
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.published_alpha = Post.objects.create(
            title="Published alpha",
            body="Published alpha body",
            author=self.author,
            language="en",
            is_published=True,
            excerpt="The excerpt of published alpha",
        )
        self.published_beta = Post.objects.create(
            title="Published beta",
            body="Published beta body",
            author=self.author,
            language="en",
            is_published=True,
            excerpt="The excerpt of published beta",
        )

    def create_via_api(self, **fields):
        self.client.force_authenticate(user=self.author)
        payload = {"title": "Curl post", "body": "curl body", **fields}
        return self.client.post(reverse("post-list"), payload, format="json")

    def test_excerpt_appears_in_list(self):
        response = self.client.get(reverse("post-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        excerpts = {post["id"]: post["excerpt"] for post in response.data["results"]}
        self.assertEqual(excerpts[self.published_alpha.pk], "The excerpt of published alpha")
        self.assertEqual(excerpts[self.published_beta.pk], "The excerpt of published beta")

    def test_create_with_excerpt_saves_it(self):
        response = self.create_via_api(excerpt="A new curl excerpt")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["excerpt"], "A new curl excerpt")
        new_post = Post.objects.get(pk=response.data["id"])
        self.assertEqual(new_post.excerpt, "A new curl excerpt")

    def test_create_without_excerpt_gives_empty_string(self):
        response = self.create_via_api()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["excerpt"], "")
        new_post = Post.objects.get(pk=response.data["id"])
        self.assertEqual(new_post.excerpt, "")

    def test_excerpt_of_300_characters_is_accepted(self):
        response = self.create_via_api(excerpt="x" * 300)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data["excerpt"]), 300)

    def test_excerpt_of_301_characters_is_rejected(self):
        count_before = Post.objects.count()

        response = self.create_via_api(excerpt="x" * 301)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("excerpt", response.data)
        self.assertEqual(Post.objects.count(), count_before)

    def test_author_can_edit_excerpt(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"slug": self.published_alpha.slug})
        slug_before = self.published_alpha.slug

        response = self.client.patch(url, {"excerpt": "updated excerpt"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.published_alpha.refresh_from_db()
        self.assertEqual(self.published_alpha.excerpt, "updated excerpt")
        self.assertEqual(self.published_alpha.slug, slug_before)


class RenderMarkdownTest(SimpleTestCase):
    def test_script_tag_and_its_content_are_removed(self):
        html = render_markdown("hello <script>alert('xss')</script>")

        self.assertNotIn("<script", html)
        self.assertNotIn("alert", html)

    def test_bold_becomes_strong(self):
        html = render_markdown("**bold**")

        self.assertIn("<strong>bold</strong>", html)

    def test_event_handler_attribute_is_removed(self):
        html = render_markdown("hello <img src=x onerror=alert(1)>")

        self.assertNotIn("onerror", html)

    def test_javascript_link_is_neutralised(self):
        html = render_markdown("[click](javascript:alert(1))")

        self.assertNotIn("javascript: ", html)
        self.assertIn("click", html)

    def test_code_block_keeps_highlight_class(self):
        html = render_markdown("```python\nprint('hi)\n```")

        self.assertIn('class="codehilite"', html)

    def test_markdown_table_becomes_html_table(self):
        html = render_markdown("| a | b |\n|---|---|\n| 1 | 2 |")

        self.assertIn("<table>", html)
        self.assertIn("<td>1</td>", html)

    def test_tamil_text_is_unchanged(self):
        html = render_markdown("தமிழ்")

        self.assertIn("தமிழ்", html)

    def test_empty_and_blank_input_give_empty_output(self):
        self.assertEqual(render_markdown(""), "")
        self.assertEqual(render_markdown("  "), "")


class PostBodyHtmlTest(APITestCase):
    def setUp(self) -> None:
        self.author = User.objects.create_user(username="author", password="pass12345")
        self.bold_post = Post.objects.create(
            title="Bold post",
            body="Published alpha **bold**",
            author=self.author,
            is_published=True,
        )

    def test_detail_returns_raw_body_and_rendered_html(self):
        url = reverse("post-detail", kwargs={"slug": self.bold_post.slug})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["body"], "Published alpha **bold**")
        self.assertIn("<strong>bold</strong>", response.data["body_html"])

    def test_script_in_stored_body_is_not_rendered_when_read_back(self):
        post = Post.objects.create(
            title="Old script post",
            body="Hello <script>alert(1)</script> end",
            author=self.author,
            is_published=True,
        )
        url = reverse("post-detail", kwargs={"slug": post.slug})

        response = self.client.get(url)

        self.assertNotIn("<script", response.data["body_html"])
        self.assertNotIn("alert", response.data["body_html"])

    def test_script_is_stored_unchanged_but_not_rendered(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-list")
        payload = {"title": "Script post", "body": "Hello <script>alert(1)</script> end"}

        response = self.client.post(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        stored = Post.objects.get(pk=response.data["id"])
        self.assertEqual(stored.body, payload["body"])
        self.assertNotIn("<script", response.data["body_html"])
        self.assertNotIn("alert", response.data["body_html"])