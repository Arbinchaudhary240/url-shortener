from rest_framework import serializers
from urllib.parse import urlsplit
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email

from .models import ShortURL


class RegistrationSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)

    def validate_first_name(self, value):
        return value.strip()

    def validate_last_name(self, value):
        return value.strip()

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Username is required.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        try:
            validate_email(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError("Enter a valid email address.") from error
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({
                "password_confirm": "Passwords do not match."
            })

        temporary_user = User(
            username=attrs["username"],
            email=attrs["email"],
        )
        try:
            validate_password(attrs["password"], temporary_user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({
                "password": list(error.messages)
            }) from error
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            first_name=validated_data["first_name"],
            last_name=validated_data["last_name"],
            password=validated_data["password"],
        )

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "first_name", "last_name")
        read_only_fields = ("id", "email")

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Username is required.")
        existing_users = User.objects.filter(username__iexact=value)
        if self.instance:
            existing_users = existing_users.exclude(pk=self.instance.pk)
        if existing_users.exists():
            raise serializers.ValidationError(
                "A user with this username already exists."
            )
        return value


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Old password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({
                "password_confirm": "Passwords do not match."
            })
        try:
            validate_password(
                attrs["password"],
                self.context["request"].user,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError({
                "password": list(error.messages)
            }) from error
        return attrs


class ShortURLSerializer(serializers.ModelSerializer):
    url = serializers.URLField(source='original_url', max_length=2048)

    def validate_url(self, value):
        parsed_url = urlsplit(value)

        if parsed_url.scheme.lower() not in {'http', 'https'}:
            raise serializers.ValidationError('Only HTTP and HTTPS URLs are allowed.')

        try:
            hostname = parsed_url.hostname
            parsed_url.port
        except ValueError as error:
            raise serializers.ValidationError(
                'The URL contains an invalid host or port.'
            ) from error

        if not parsed_url.netloc or not hostname:
            raise serializers.ValidationError(
                'The URL must include a valid hostname.'
            )

        if parsed_url.username or parsed_url.password:
            raise serializers.ValidationError(
                'URLs must not contain embedded credentials.'
            )

        return value

    class Meta:
        model = ShortURL
        fields = ('short_code', 'url')
        read_only_fields = ('short_code',)