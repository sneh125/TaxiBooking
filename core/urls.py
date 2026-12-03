from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = 'core'

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='core:admin_login', permanent=False), name='home'),
    path('login/', views.admin_login, name='admin_login'),
    path('register/', views.admin_register, name='admin_register'),
    path('forgot-password/', views.admin_forgot_password, name='admin_forgot_password'),
    path('verify-otp/', views.admin_verify_otp, name='admin_verify_otp'),
    path('reset-password/', views.admin_reset_password, name='admin_reset_password'),
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('drivers-placeholder/', views.drivers_placeholder, name='drivers_placeholder'),
    path('drivers/', views.driver_list, name='driver_list'),
    path('drivers/<int:driver_id>/', views.driver_detail, name='driver_detail'),
    path('drivers/<int:driver_id>/delete/', views.driver_delete, name='driver_delete'),
    path('bookings/', views.bookings_placeholder, name='bookings_placeholder'),
    path('users-placeholder/', views.users_placeholder, name='users_placeholder'),
    path('users/', views.user_list, name='user_list'),
    path('users/<int:user_id>/', views.user_detail, name='user_detail'),
    path('users/<int:user_id>/edit/', views.user_edit, name='user_edit'),
    path('users/<int:user_id>/delete/', views.user_delete, name='user_delete'),
    path('user/register/', views.user_register, name='user_register'),
    path('user/login/', views.user_login, name='user_login'),
    path('user/forgot-password/', views.user_forgot_password, name='user_forgot_password'),
    path('user/verify-otp/', views.user_verify_otp, name='user_verify_otp'),
    path('user/reset-password/', views.user_reset_password, name='user_reset_password'),
    path('otp-reset/<str:user_type>/', views.otp_password_reset, name='otp_password_reset'),
    path('otp-reset/<str:user_type>/resend/', views.otp_resend, name='otp_resend'),
    path('user/dashboard/', views.user_dashboard, name='user_dashboard'),
    path('user/logout/', views.user_logout, name='user_logout'),
    path('driver/register/', views.driver_register, name='driver_register'),
    path('driver/login/', views.driver_login, name='driver_login'),
    path('driver/forgot-password/', views.driver_forgot_password, name='driver_forgot_password'),
    path('driver/verify-otp/', views.driver_verify_otp, name='driver_verify_otp'),
    path('driver/reset-password/', views.driver_reset_password, name='driver_reset_password'),
    path('driver/dashboard/', views.driver_dashboard, name='driver_dashboard'),
    path('driver/logout/', views.driver_logout, name='driver_logout'),
    path('logout/', views.admin_logout, name='admin_logout'),
]
