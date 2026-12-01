from django.contrib import admin

from .models import AdminProfile, PasswordResetOTP


@admin.register(AdminProfile)
class AdminProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'user', 'email', 'role', 'is_active', 'created_at')
    list_filter = ('is_active', 'role', 'created_at')
    search_fields = ('full_name', 'email', 'user__username')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(PasswordResetOTP)
class PasswordResetOTPAdmin(admin.ModelAdmin):
    list_display = ('email', 'user_type', 'created_at', 'expires_at', 'is_used', 'attempts')
    list_filter = ('user_type', 'is_used')
    search_fields = ('email',)
    readonly_fields = ('otp_hash', 'created_at')
