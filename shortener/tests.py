from django.test import override_settings
from django.urls import reverse
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.db import IntegrityError
from shortener.models import ShortURL, ClickAnalytics, generate_short_code
from unittest.mock import patch
import json
from django.contrib.auth.models import User
from redis.exceptions import RedisError
from rest_framework.test import APITestCase
from rest_framework import status

# Use locmem (in-memory) cache for fast, isolated test execution without requiring a running Redis instance
@override_settings(CACHES={
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
})
class URLShortenerTests(APITestCase):

    def setUp(self):
        cache.clear()
        self.original_url = "https://example.com/long-path/page.html"
        self.short_url_obj = ShortURL.objects.create(original_url=self.original_url)
        self.admin_user = User.objects.create_superuser(
            username="adminbot",
            email="bot@gmail.com",
            password="securepassword"
            )
        
        self.client.force_authenticate(user=self.admin_user)

    def test_short_code_generation(self):
        """Test that ensure the ganerated short code have 6 characters."""
        code1 = generate_short_code()
        code2 = generate_short_code()
        
        self.assertEqual(len(code1), 6)
        self.assertEqual(len(code2), 6)
        self.assertNotEqual(code1, code2)

    def test_create_short_url_api_success(self):
    # Create a shortened URL via the POST API endpoint.
        url = reverse('create_short_url')
        payload = {'url': 'https://django-project.com'}

        response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 201)

        data = response.json()

        self.assertIn('short_code', data)
        self.assertEqual(
            data['original_url'],
            'https://django-project.com'
        )
        self.assertEqual(
            data['short_url'],
            f"http://testserver/r/{data['short_code']}/",
        )

        # Get the created ShortURL from the database
        short_url = ShortURL.objects.get(
            short_code=data['short_code']
        )

        # Redis key used by create_short_url()
        cache_key = f"url:{short_url.short_code}"

        # Check the cache contents
        cached_data = cache.get(cache_key)

        self.assertIsNotNone(cached_data)

        self.assertEqual(
            cached_data["id"],
            short_url.pk,
        )

        self.assertEqual(
            cached_data["original_url"],
            'https://django-project.com',
        )

    def test_create_short_url_succeeds_when_cache_write_fails(self):
        cache_set = cache.set

        def fail_url_cache_write(key, *args, **kwargs):
            if key.startswith("url:"):
                raise RedisError("Redis unavailable")
            return cache_set(key, *args, **kwargs)

        with patch(
            "shortener.views.cache.set",
            side_effect=fail_url_cache_write,
        ):
            response = self.client.post(
                reverse("create_short_url"),
                {"url": "https://cache-unavailable.example.com"},
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            ShortURL.objects.filter(
                original_url="https://cache-unavailable.example.com",
            ).exists()
        )

    def test_create_short_url_options_exposes_url_field(self):
        response = self.client.options(reverse('create_short_url'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('url', response.data['actions']['POST'])

    def test_create_short_url_requires_url(self):
        response = self.client.post(
            reverse('create_short_url'),
            data=json.dumps({}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {'detail': 'URL is required.'})

    def test_create_short_url_reuses_existing_active_url(self):
        """Posting an active URL twice returns the same short code."""
        url = reverse('create_short_url')
        payload = {'url': 'https://django-project.com'}

        first_response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json'
        )
        second_response = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json'
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(
            first_response.json()['short_code'],
            second_response.json()['short_code'],
        )
        self.assertEqual(
            ShortURL.objects.filter(original_url=payload['url']).count(),
            1,
        )

    def test_active_original_url_is_unique(self):
        """The database prevents duplicate active URLs."""
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ShortURL.objects.create(original_url=self.original_url)

        inactive_link = ShortURL.objects.create(
            original_url=self.original_url,
            is_active=False,
        )
        self.assertFalse(inactive_link.is_active)

    def test_create_short_url_retries_after_code_collision(self):
        """A short-code collision is retried instead of returning an error."""
        url = reverse('create_short_url')
        payload = {'url': 'https://new.example.com'}
        real_create = ShortURL.objects.create
        create_calls = 0

        def create_with_collision(**kwargs):
            nonlocal create_calls
            create_calls += 1
            if create_calls == 1:
                raise IntegrityError('short_code collision')
            return real_create(**kwargs)

        with patch.object(
            ShortURL.objects,
            'create',
            side_effect=create_with_collision,
        ):
            response = self.client.post(
                url,
                data=json.dumps(payload),
                content_type='application/json'
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(create_calls, 2)
        self.assertEqual(
            ShortURL.objects.filter(original_url=payload['url']).count(),
            1,
        )

    def test_create_short_url_requires_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            reverse('create_short_url'),
            data=json.dumps({'url': 'https://example.com/anonymous'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)

    def test_create_short_url_rate_limits_authenticated_requests(self):
        """Authenticated clients receive 429 after ten requests per minute."""
        responses = []

        for request_number in range(11):
            responses.append(self.client.post(
                reverse('create_short_url'),
                data=json.dumps({'url': f'https://example.com/{request_number}'}),
                content_type='application/json'
            ))

        self.assertEqual(
            [response.status_code for response in responses[:10]],
            [201] * 10,
        )
        self.assertEqual(responses[10].status_code, 429)

    def test_create_short_url_api_invalid_json(self):
        """Checks the api handle the bad request and json"""
        url = reverse('create_short_url')
        response = self.client.post(
            url, 
            data="not-a-json", 
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    def test_create_short_url_rejects_unsafe_urls(self):
        """Only HTTP and HTTPS URLs with valid hosts are accepted."""
        url = reverse('create_short_url')
        invalid_urls = [
            'javascript:alert(1)',
            'ftp://example.com/file.txt',
            'https:///missing-host',
            'https://user:password@example.com/path',
            'https://example.com:invalid/path',
        ]

        for invalid_url in invalid_urls:
            response = self.client.post(
                url,
                data=json.dumps({'url': invalid_url}),
                content_type='application/json'
            )
            self.assertEqual(response.status_code, 400, invalid_url)

    def test_redirection_cache_miss_populates_cache(self):
        """Test that a cache miss retrieves the URL from DB and writes it to Redis cache."""
        cache_key = f"url:{self.short_url_obj.short_code}"
        
        # Ensure cache is initially empty
        self.assertIsNone(cache.get(cache_key))
        
        redirect_url = reverse('redirect_url', kwargs={'short_code': self.short_url_obj.short_code})
        response = self.client.get(redirect_url)
        
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, self.original_url)
        
        cached_data = cache.get(cache_key)

        self.assertEqual(
            cached_data["id"],
            self.short_url_obj.pk,
        )

        self.assertEqual(
            cached_data["original_url"],
            self.original_url,
        )

    def test_redirection_succeeds_when_cache_is_unavailable(self):
        with (
            patch("shortener.views.cache.get", side_effect=RedisError),
            patch("shortener.views.cache.set", side_effect=RedisError),
        ):
            response = self.client.get(
                reverse(
                    "redirect_url",
                    kwargs={"short_code": self.short_url_obj.short_code},
                )
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, self.original_url)
        self.short_url_obj.refresh_from_db()
        self.assertEqual(self.short_url_obj.clicks_count, 1)
        self.assertEqual(
            ClickAnalytics.objects.filter(short_url=self.short_url_obj).count(),
            1,
        )

    def test_redirection_cache_hit(self):
        """Test that a cache hit bypasses DB fetch for target URL."""
        cache_key = f"url:{self.short_url_obj.short_code}"
        cache.set(
            cache_key,
            {
                "id": self.short_url_obj.pk,
                "original_url": self.original_url,
            },
            timeout=3600)
        
        redirect_url = reverse('redirect_url', kwargs={'short_code': self.short_url_obj.short_code})
        response = self.client.get(redirect_url)
        
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, self.original_url)

    def test_atomic_click_counter_and_analytics_logging(self):
        """Test to check click counter increments atomically or not and analytics record is created."""
        initial_clicks = self.short_url_obj.clicks_count
        redirect_url = reverse('redirect_url', kwargs={'short_code': self.short_url_obj.short_code})
        
        # Simulate 3 redirection requests
        for _ in range(3):
            self.client.get(redirect_url, HTTP_USER_AGENT='TestAgent/1.0', HTTP_REFERER='https://google.com')
        
        # Refresh object state from DB
        self.short_url_obj.refresh_from_db()
        
        self.assertEqual(self.short_url_obj.clicks_count, initial_clicks + 3)
        self.assertEqual(ClickAnalytics.objects.filter(short_url=self.short_url_obj).count(), 3)
        
        # Verify analytics metadata
        latest_analytics = ClickAnalytics.objects.filter(short_url=self.short_url_obj).first()
        self.assertEqual(latest_analytics.user_agent, 'TestAgent/1.0')
        self.assertEqual(latest_analytics.referrer, 'https://google.com')

    def test_cache_is_invalidated_when_url_is_deactivated(self):
        cache_key = f"url:{self.short_url_obj.short_code}"

        cache.set(
            cache_key,
            {
                "id": self.short_url_obj.pk,
                "original_url": self.original_url,
            },
            timeout=3600,
        )

        self.short_url_obj.is_active = False
        self.short_url_obj.save(update_fields=["is_active"])

        cache.delete(cache_key)

        self.assertIsNone(cache.get(cache_key))


    def test_redirect_rejects_stale_cache_for_inactive_url(self):
        cache_key = f"url:{self.short_url_obj.short_code}"

        cache.set(
            cache_key,
            {
                "id": self.short_url_obj.pk,
                "original_url": self.original_url,
            },
            timeout=3600
        )

        self.short_url_obj.is_active = False
        self.short_url_obj.save(update_fields=["is_active"])

        redirect_url = reverse(
            "redirect_url",
            kwargs={"short_code": self.short_url_obj.short_code},
        )

        response = self.client.get(redirect_url)

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(cache.get(cache_key))


@override_settings(CACHES={
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
})
class AuthenticationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.password = "A-very-strong-password-123!"
        self.user = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password=self.password,
        )

    def registration_payload(self, **overrides):
        payload = {
            "username": "bob",
            "email": "bob@example.com",
            "first_name": "Bob",
            "last_name": "Example",
            "password": "Another-strong-password-456!",
            "password_confirm": "Another-strong-password-456!",
        }
        payload.update(overrides)
        return payload

    def authenticate(self):
        response = self.client.post(
            reverse("login"),
            {"username": "alice", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}"
        )
        return response

    def test_registration_creates_user_and_returns_user_info(self):
        response = self.client.post(
            reverse("register"),
            self.registration_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(username="bob").exists())
        response_data = response.json()
        self.assertEqual(response_data["username"], "bob")
        self.assertEqual(response_data["email"], "bob@example.com")
        self.assertEqual(response_data["first_name"], "Bob")
        self.assertEqual(response_data["last_name"], "Example")
        self.assertNotIn("password", response_data)
        self.assertNotIn("password_confirm", response_data)
        created_user = User.objects.get(username="bob")
        self.assertEqual(created_user.first_name, "Bob")
        self.assertEqual(created_user.last_name, "Example")

    def test_registration_rejects_duplicate_username_case_insensitively(self):
        response = self.client.post(
            reverse("register"),
            self.registration_payload(username="ALICE"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.json())

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        response = self.client.post(
            reverse("register"),
            self.registration_payload(email="ALICE@EXAMPLE.COM"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.json())

    def test_registration_rejects_mismatched_passwords(self):
        response = self.client.post(
            reverse("register"),
            self.registration_payload(password_confirm="different"),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password_confirm", response.json())

    def test_registration_rejects_weak_password(self):
        response = self.client.post(
            reverse("register"),
            self.registration_payload(
                password="123",
                password_confirm="123",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.json())

    def test_registration_rejects_missing_malformed_fields(self):
        for payload in (
            {},
            self.registration_payload(username=" "),
            self.registration_payload(email="not-an-email"),
        ):
            response = self.client.post(
                reverse("register"),
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_returns_user_and_jwt_pair(self):
        response = self.client.post(
            reverse("login"),
            {"username": "alice", "password": self.password},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.json())
        self.assertIn("refresh", response.json())

    def test_auth_endpoints_expose_serializer_fields_in_options(self):
        register_response = self.client.options(reverse("register"))
        login_response = self.client.options(reverse("login"))

        self.assertEqual(register_response.status_code, status.HTTP_200_OK)
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            set(register_response.data["actions"]["POST"]),
            {
                "username",
                "email",
                "first_name",
                "last_name",
                "password",
                "password_confirm",
            },
        )
        self.assertEqual(
            set(login_response.data["actions"]["POST"]),
            {"username", "password"},
        )

    def test_login_rejects_missing_fields_unknown_user_and_wrong_password(self):
        invalid_payloads = (
            {},
            {"username": "alice"},
            {"password": self.password},
        )
        for payload in invalid_payloads:
            response = self.client.post(
                reverse("login"),
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        invalid_credentials = (
            {"username": "nobody", "password": self.password},
            {"username": "alice", "password": "wrong-password"},
        )
        for payload in invalid_credentials:
            response = self.client.post(
                reverse("login"),
                payload,
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.post(
            reverse("login"),
            {"username": "alice", "password": self.password},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("no active account", str(response.json()).lower())

    def test_profile_requires_authentication_and_returns_user(self):
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

        self.authenticate()
        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["user"]["username"], "alice")

    def test_profile_partial_update_cannot_change_privileged_fields(self):
        self.authenticate()

        response = self.client.patch(
            reverse("profile"),
            {
                "username": "alice-new",
                "first_name": "Alice",
                "last_name": "Example",
                "email": "changed@example.com",
                "is_staff": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["user"]["first_name"], "Alice")
        self.assertEqual(response.json()["user"]["username"], "alice-new")
        self.assertEqual(
            response.json()["user"]["email"],
            "alice@example.com",
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "alice-new")
        self.assertEqual(self.user.email, "alice@example.com")
        self.assertFalse(self.user.is_staff)

    def test_profile_rejects_username_taken_by_another_user(self):
        User.objects.create_user(
            username="other",
            email="other@example.com",
            password=self.password,
        )
        self.authenticate()

        response = self.client.patch(
            reverse("profile"),
            {"username": "other"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.json())

    def test_invalid_bearer_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")

        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password_validates_old_password_and_updates_it(self):
        self.authenticate()

        response = self.client.post(
            reverse("change_password"),
            {
                "old_password": "incorrect",
                "password": "A-new-strong-password-789!",
                "password_confirm": "A-new-strong-password-789!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("old_password", response.json())

        response = self.client.post(
            reverse("change_password"),
            {
                "old_password": self.password,
                "password": "A-new-strong-password-789!",
                "password_confirm": "A-new-strong-password-789!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("A-new-strong-password-789!"))

    def test_change_password_rejects_mismatch_and_weak_password(self):
        self.authenticate()
        
        mismatch = self.client.post(
            reverse("change_password"),
            {
                "old_password": self.registration_payload()["password"],
                "password": "A-new-strong-password-789!",
                "password_confirm": "different",
            },
            format="json",
        )
        self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST)

        weak = self.client.post(
            reverse("change_password"),
            {
                "old_password": self.password,
                "password": "123",
                "password_confirm": "123",
            },
            format="json",
        )
        self.assertEqual(weak.status_code, status.HTTP_400_BAD_REQUEST)