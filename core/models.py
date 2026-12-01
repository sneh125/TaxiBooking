import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone


class AdminProfile(models.Model):
    """Custom Admin profile table integrated with Django's authentication User model."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='admin_profile',
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=60, default='System Administrator')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'admin_profiles'
        verbose_name = 'Admin Profile'
        verbose_name_plural = 'Admin Profiles'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.full_name} ({self.user.username})'


class PasswordResetOTP(models.Model):
    """Stores temporary hashed 6-digit OTPs with expiry and attempt limits."""

    USER_TYPE_CHOICES = [
        ('admin', 'Admin'),
        ('passenger', 'Passenger'),
        ('driver', 'Driver'),
    ]
    EXPIRY_MINUTES = 10
    MAX_ATTEMPTS = 5

    email = models.EmailField(db_index=True)
    user_type = models.CharField(max_length=20, choices=USER_TYPE_CHOICES)
    otp_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.email} ({self.user_type})'

    def is_expired(self):
        """Return True when the OTP has passed its expiry timestamp."""
        return timezone.now() > self.expires_at

    def remaining_seconds(self):
        """Return remaining seconds until expiry (0 if expired)."""
        delta = int((self.expires_at - timezone.now()).total_seconds())
        return max(0, delta)

    @classmethod
    def create_otp(cls, email, user_type):
        """Invalidate older unused OTPs and generate a fresh hashed 6-digit OTP."""
        clean_email = email.strip().lower()
        # Invalidate any older unused OTPs for this email + user_type
        cls.objects.filter(
            email__iexact=clean_email,
            user_type=user_type,
            is_used=False,
        ).update(is_used=True)

        # Generate a cryptographically secure 6-digit OTP using secrets
        raw_otp = str(100000 + secrets.randbelow(900000))
        record = cls.objects.create(
            email=clean_email,
            user_type=user_type,
            otp_hash=make_password(raw_otp),
            expires_at=timezone.now() + timedelta(minutes=cls.EXPIRY_MINUTES),
        )
        return record, raw_otp

    def verify_otp(self, raw_otp):
        """Validate OTP against expiry, used state, max attempts, and hash."""
        if self.is_used:
            return False, 'OTP already used. Please request a new one.'
        if self.is_expired():
            return False, 'OTP expired. Please request a new one.'
        if self.attempts >= self.MAX_ATTEMPTS:
            return False, 'Too many attempts. Please request a new OTP.'

        if check_password(raw_otp, self.otp_hash):
            return True, ''

        # Increment failed attempts and lock OTP after MAX_ATTEMPTS tries
        self.attempts += 1
        update_fields = ['attempts']
        if self.attempts >= self.MAX_ATTEMPTS:
            self.is_used = True
            update_fields.append('is_used')
            self.save(update_fields=update_fields)
            return False, 'Too many attempts. Please request a new OTP.'

        self.save(update_fields=update_fields)
        return False, 'Invalid OTP. Please check your email and try again.'
