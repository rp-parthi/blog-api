from django.contrib.auth.models import User
from django.urls import reverse
from django.conf import settings
from rest_framework import status
from rest_framework.test import APITestCase
from .models import Post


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
        url = reverse("post-detail", kwargs={"pk": self.ta_post.pk})

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Post.objects.filter(pk=self.ta_post.pk).exists())

    def test_post_not_found(self):
        url = reverse("post-detail", kwargs={"pk": 999})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user1_can_rename_own_post(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-detail", kwargs={"pk": self.en_post.pk})
        payload = {"title": "Renamed"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.en_post.refresh_from_db()
        self.assertEqual(self.en_post.title, "Renamed")

    def test_patch_other_author_post(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-detail", kwargs={"pk": self.ta_post.pk})
        payload = {"title": "Hacked"}

        response = self.client.patch(url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.ta_post.refresh_from_db()
        self.assertEqual(self.ta_post.title, "தமிழ்")

    def test_delete_own_post(self):
        self.client.force_authenticate(user=self.user1)
        url = reverse("post-detail", kwargs={"pk": self.en_post.pk})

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
        url = reverse("post-detail", kwargs={"pk": self.draft.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_user_cannot_open_draft_details(self):
        self.client.force_authenticate(user=self.other)
        url = reverse("post-detail", kwargs={"pk": self.draft.pk})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_author_can_open_own_draft_detail(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"pk": self.draft.pk})

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_author_can_publish_draft(self):
        self.client.force_authenticate(user=self.author)
        url = reverse("post-detail", kwargs={"pk": self.draft.pk})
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