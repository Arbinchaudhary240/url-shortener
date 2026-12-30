from django.shortcuts import get_object_or_404, redirect
from django.http import JsonResponse
from django.core.cache import cache
from django.db import IntegrityError ,transaction
from django.db.models import F
from redis.exceptions import RedisError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.generics import CreateAPIView, GenericAPIView, RetrieveUpdateAPIView
import logging
from .cache import get_url_cache_key

from .models import ShortURL, ClickAnalytics
from .serializers import (
    ShortURLSerializer,
    RegistrationSerializer,
    UserSerializer,
    ChangePasswordSerializer,
)
from rest_framework_simplejwt.tokens import RefreshToken

CACHE_TTL = 60 * 60 * 24  #cache time limit 24 hrs in sec.
MAX_CREATE_ATTEMPTS = 5
logger = logging.getLogger(__name__)


class RegisterView(CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]


class ProfileView(RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)
        return Response({"user": response.data}, status=response.status_code)

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        return Response({"user": response.data}, status=response.status_code)


class ChangePasswordView(GenericAPIView):
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["password"])
        request.user.save(update_fields=["password"])
        return Response({"detail": "Password changed successfully."})


class CreateShortURLView(GenericAPIView):
    serializer_class = ShortURLSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        """
        API endpoint to generate a shortened URL.
        Payload: {"url": "https://example.com/long-url"}
        """
        original_url = request.data.get('url')

        if not original_url:
            return Response(
                {"detail": "URL is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        saved_link = ShortURL.objects.filter(
            original_url=original_url,
            is_active=True,
        ).first()

        is_created = False

        if saved_link is None:
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)

            for attempt in range(MAX_CREATE_ATTEMPTS):
                try:
                    with transaction.atomic():
                        saved_link = serializer.save()

                    is_created = True
                    break

                except IntegrityError:
                    saved_link = ShortURL.objects.filter(
                        original_url=original_url,
                        is_active=True,
                    ).first()

                    if saved_link is not None:
                        break

                    logger.warning(
                        "Short URL creation conflict. Attempt %s/%s",
                        attempt + 1,
                        MAX_CREATE_ATTEMPTS,
                    )

                    if attempt == MAX_CREATE_ATTEMPTS - 1:
                        logger.exception("Failed to create short url after retries.")
                        raise

        if saved_link is None:
            return Response(
                {"detail": "Unable to create short url."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        cache_key = get_url_cache_key(saved_link.short_code)

        try:
            cache.set(
                cache_key,
                {
                    "id": saved_link.pk,
                    "original_url": saved_link.original_url,
                },
                timeout=CACHE_TTL,
            )
        except RedisError:
            logger.exception(
                "Redis cache update failed for short code %s.",
                saved_link.short_code,
            )

        full_short_url = request.build_absolute_uri(f"/r/{saved_link.short_code}/")

        return Response({
            "short_code": saved_link.short_code,
            "original_url": saved_link.original_url,
            "short_url": full_short_url,
        }, status=(
            status.HTTP_201_CREATED if is_created else status.HTTP_200_OK
        ))

def redirect_url(request, short_code):
    """
    Handles redirection with Redis Cache-Aside & atomic click tracking.
    """
    cache_key = f"url:{short_code}"
    try:
        cached_data = cache.get(cache_key)
    except RedisError:
        logger.exception(
            "Redis cache lookup failed for short code %s; falling back to the database.",
            short_code,
        )
        cached_data = None

    if cached_data is not None:
        # Cache hit: Fetch object
        short_url_id = cached_data["id"]
        target_url = cached_data["original_url"]
        
    else:
        # Cache miss: Query DB and populate cache
        url_code = get_object_or_404(ShortURL, short_code=short_code, is_active=True)

        short_url_id = url_code.pk
        target_url = url_code.original_url

        try:
            cache.set(
                cache_key,
                {
                    "id": short_url_id,
                    "original_url": target_url,
                },
                timeout=CACHE_TTL
            )
        except RedisError:
            logger.exception(
                "Redis cache update failed for short code %s.",
                short_code,
            )

    # Extract visitor IP
    ip = request.META.get('HTTP_X_FORWARDED_FOR')
    if ip:
        visitor_ip = ip.split(',')[0].strip()
    else:
        visitor_ip = request.META.get('REMOTE_ADDR')

    with transaction.atomic():
        updated = ShortURL.objects.filter(
            pk=short_url_id,
            is_active=True,
        ).update(
            clicks_count=F("clicks_count") + 1
        )

        if updated == 0:
            cache.delete(cache_key)
            return JsonResponse(
                {"error": "URL inactive or missing"},
                status=404,
            )
        
        # Log visitor analytics
        ClickAnalytics.objects.create(
            short_url_id=short_url_id,
            ip_address=visitor_ip,
            user_agent=request.META.get('HTTP_USER_AGENT', ''),
            referrer=request.META.get('HTTP_REFERER', '')
        )

    return redirect(target_url)