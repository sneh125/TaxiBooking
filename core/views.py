import time
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .forms import (
    AdminForgotPasswordForm,
    AdminLoginForm,
    AdminRegistrationForm,
    AdminResetPasswordForm,
    AdminVerifyOTPForm,
    DriverForgotPasswordForm,
    DriverForm,
    DriverLoginForm,
    DriverRegistrationForm,
    DriverResetPasswordForm,
    DriverVerifyOTPForm,
    OTPResetPasswordForm,
    PassengerUserForm,
    UserForgotPasswordForm,
    UserLoginForm,
    UserRegistrationForm,
    UserResetPasswordForm,
    UserVerifyOTPForm,
)
from .models import AdminProfile, PasswordResetOTP
from driver.models import Driver
from user.models import User as PassengerUser

User = get_user_model()


def _is_admin_user(user):
    """Return True if the user is an active administrator."""
    if not (user.is_authenticated and user.is_active and (user.is_staff or user.is_superuser)):
        return False
    admin_profile = getattr(user, 'admin_profile', None)
    if admin_profile is not None and not admin_profile.is_active:
        return False
    return True


@never_cache
def admin_login(request):
    """Handle manual administrator login using Django's built-in authentication."""
    if _is_admin_user(request.user):
        return redirect('core:admin_dashboard')

    form = AdminLoginForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST':
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            user = authenticate(request, username=username, password=password)

            if user is None:
                form.add_error(None, 'Invalid username or password. Please try again.')
            elif not user.is_active:
                form.add_error(None, 'This account is inactive. Please contact the system administrator.')
            elif not (user.is_staff or user.is_superuser):
                form.add_error(None, 'Access denied. Administrator privileges are required to sign in.')
            elif getattr(user, 'admin_profile', None) is not None and not user.admin_profile.is_active:
                form.add_error(None, 'This administrator profile is inactive. Please contact the system administrator.')
            else:
                login(request, user)
                next_url = request.POST.get('next') or request.GET.get('next')
                if next_url and url_has_allowed_host_and_scheme(
                    url=next_url,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    return redirect(next_url)
                return redirect('core:admin_dashboard')

    context = {
        'form': form,
        'next': request.POST.get('next') or request.GET.get('next', ''),
    }
    return render(request, 'core/login.html', context)


@never_cache
def admin_register(request):
    """Handle manual administrator registration and store profile in AdminProfile."""
    form = AdminRegistrationForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'Admin account registered successfully. Please sign in.')
            return redirect('core:admin_login')
        messages.error(request, 'Registration failed. Please fix the errors below.')

    return render(request, 'core/register.html', {'form': form})


def _get_admin_context(request):
    """Return common admin profile details for Bootstrap admin templates."""
    admin_profile = getattr(request.user, 'admin_profile', None)
    admin_full_name = (
        admin_profile.full_name
        if admin_profile
        else (request.user.get_full_name() or request.user.username)
    )
    admin_email = (admin_profile.email if admin_profile else request.user.email) or 'Not provided'
    admin_role = (
        admin_profile.role
        if admin_profile
        else ('Superuser' if request.user.is_superuser else 'Staff Administrator')
    )
    return {
        'admin_profile': admin_profile,
        'admin_full_name': admin_full_name,
        'admin_email': admin_email,
        'admin_role': admin_role,
    }


@never_cache
@login_required
def admin_dashboard(request):
    """Render the administrator dashboard after successful authentication."""
    if not _is_admin_user(request.user):
        logout(request)
        messages.error(request, 'Access denied. Administrator privileges are required.')
        return redirect('core:admin_login')

    context = {
        **_get_admin_context(request),
        'total_users': PassengerUser.objects.count(),
        'total_admins': AdminProfile.objects.count(),
        'total_drivers': Driver.objects.count(),
        'total_bookings': 0,
        'active_nav': 'dashboard',
    }
    return render(request, 'core/dashboard.html', context)


# Task 15: Placeholder views for future modules (Drivers, Users, Bookings)
@never_cache
@login_required
def drivers_placeholder(request):
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')
    context = {
        **_get_admin_context(request),
        'module_name': 'Drivers',
        'module_description': 'Driver registration, license verification, and vehicle assignment will be managed here.',
        'active_nav': 'drivers',
    }
    return render(request, 'core/placeholder.html', context)


@never_cache
@login_required
def users_placeholder(request):
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')
    context = {
        **_get_admin_context(request),
        'module_name': 'Users',
        'module_description': 'Passenger management module overview.',
        'active_nav': 'users',
    }
    return render(request, 'core/placeholder.html', context)


@never_cache
@login_required
def bookings_placeholder(request):
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')
    context = {
        **_get_admin_context(request),
        'module_name': 'Bookings',
        'module_description': 'Taxi ride bookings, fare calculation, and dispatch tracking will be managed here.',
        'active_nav': 'bookings',
    }
    return render(request, 'core/placeholder.html', context)


# Tasks 22-25: Driver listing, search, profile, empty booking history, and delete
@never_cache
@login_required
def driver_list(request):
    """List all drivers, support search, and allow adding a new driver."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    form = DriverForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'New driver added successfully.')
        return redirect('core:driver_list')

    search_query = request.GET.get('q', '').strip()
    drivers = Driver.objects.order_by('-created_at')
    if search_query:
        drivers = drivers.filter(
            Q(name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(license_number__icontains=search_query)
            | Q(mobile__icontains=search_query)
        )

    context = {
        **_get_admin_context(request),
        'drivers': drivers,
        'form': form,
        'search_query': search_query,
        'active_nav': 'drivers',
    }
    return render(request, 'core/drivers_list.html', context)


@never_cache
@login_required
def driver_detail(request, driver_id):
    """Display detailed profile and empty booking history placeholder for a driver."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    driver = get_object_or_404(Driver, pk=driver_id)
    context = {
        **_get_admin_context(request),
        'driver': driver,
        'active_nav': 'drivers',
    }
    return render(request, 'core/driver_detail.html', context)


@require_POST
@login_required
def driver_delete(request, driver_id):
    """Delete an existing driver."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    driver = get_object_or_404(Driver, pk=driver_id)
    name = driver.name
    driver.delete()
    messages.success(request, f'Driver "{name}" deleted successfully.')
    return redirect('core:driver_list')


def _get_logged_in_passenger(request):
    """Return the logged-in PassengerUser from session, or None."""
    passenger_id = request.session.get('passenger_user_id')
    if not passenger_id:
        return None
    return PassengerUser.objects.filter(pk=passenger_id).first()


# Task 26: Public User Registration page
@never_cache
def user_register(request):
    """Handle passenger/user registration with name, email, phone, and password."""
    form = UserRegistrationForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(
                request,
                'Account registered successfully! Please sign in.',
            )
            return redirect('core:user_login')
        messages.error(request, 'Registration failed. Please fix the errors below.')

    return render(request, 'core/user_register.html', {'form': form})


@never_cache
def user_login(request):
    """Handle passenger login using email and hashed password verification."""
    if _get_logged_in_passenger(request) is not None:
        return redirect('core:user_dashboard')

    form = UserLoginForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        password = form.cleaned_data['password']
        passenger = PassengerUser.objects.filter(email__iexact=email).first()

        if passenger is None or not check_password(password, passenger.password):
            form.add_error(None, 'Invalid email or password. Please try again.')
        else:
            request.session['passenger_user_id'] = passenger.pk
            messages.success(request, f'Welcome back, {passenger.name}!')
            return redirect('core:user_dashboard')

    return render(request, 'core/user_login.html', {'form': form})


@never_cache
def user_dashboard(request):
    """Render the passenger dashboard after login."""
    passenger = _get_logged_in_passenger(request)
    if passenger is None:
        request.session.pop('passenger_user_id', None)
        messages.error(request, 'Please sign in to access your dashboard.')
        return redirect('core:user_login')

    return render(request, 'core/user_dashboard.html', {'passenger': passenger})


@require_POST
def user_logout(request):
    """Sign out the current passenger and redirect to user login."""
    request.session.pop('passenger_user_id', None)
    messages.success(request, 'You have been signed out successfully.')
    return redirect('core:user_login')


# Task 17: User listing page for admin with add / edit / delete options
@never_cache
@login_required
def user_list(request):
    """List all Taxi Booking users and allow adding a new user."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    form = PassengerUserForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'New user added successfully.')
        return redirect('core:user_list')

    search_query = request.GET.get('q', '').strip()
    users = PassengerUser.objects.order_by('-created_at')
    if search_query:
        users = users.filter(
            Q(name__icontains=search_query) | Q(email__icontains=search_query)
        )

    context = {
        **_get_admin_context(request),
        'users': users,
        'form': form,
        'search_query': search_query,
        'active_nav': 'users',
    }
    return render(request, 'core/users_list.html', context)


@never_cache
@login_required
def user_detail(request, user_id):
    """Display detailed profile information for a single user."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    passenger = get_object_or_404(PassengerUser, pk=user_id)
    context = {
        **_get_admin_context(request),
        'passenger': passenger,
        'active_nav': 'users',
    }
    return render(request, 'core/user_detail.html', context)


@never_cache
@login_required
def user_edit(request, user_id):
    """Edit an existing user's details."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    passenger = get_object_or_404(PassengerUser, pk=user_id)
    form = PassengerUserForm(request.POST if request.method == 'POST' else None, instance=passenger)

    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'User "{passenger.name}" updated successfully.')
        return redirect('core:user_list')

    context = {
        **_get_admin_context(request),
        'form': form,
        'passenger': passenger,
        'active_nav': 'users',
    }
    return render(request, 'core/user_edit.html', context)


@require_POST
@login_required
def user_delete(request, user_id):
    """Delete an existing user."""
    if not _is_admin_user(request.user):
        return redirect('core:admin_login')

    passenger = get_object_or_404(PassengerUser, pk=user_id)
    name = passenger.name
    passenger.delete()
    messages.success(request, f'User "{name}" deleted successfully.')
    return redirect('core:user_list')


@require_POST
def admin_logout(request):
    """Log out the current administrator and redirect to the login page."""
    logout(request)
    messages.success(request, 'You have been signed out successfully.')
    return redirect('core:admin_login')


OTP_EXPIRY_SECONDS = 600  # 10 minutes
OTP_RESEND_COOLDOWN_SECONDS = 45  # 45 seconds


def _mask_email(email):
    """Mask an email address like rahul@gmail.com -> ra***@gmail.com."""
    if not email or '@' not in email:
        return email or ''
    local, domain = email.split('@', 1)
    visible = local[:2] if len(local) > 2 else local[:1]
    return f'{visible}***@{domain}'


def _get_resend_cooldown(request, user_type):
    """Return remaining cooldown seconds before a user can resend an OTP."""
    last_sent = request.session.get(f'otp_resend_at_{user_type}')
    if not last_sent:
        return 0
    elapsed = int(time.time() - float(last_sent))
    return max(0, OTP_RESEND_COOLDOWN_SECONDS - elapsed)


def _find_admin_by_email(email):
    """Return an active admin User matching the given email, or None."""
    profile = AdminProfile.objects.select_related('user').filter(email__iexact=email).first()
    if profile and profile.is_active and profile.user.is_active and (profile.user.is_staff or profile.user.is_superuser):
        return profile.user

    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user and (user.is_staff or user.is_superuser):
        user_profile = getattr(user, 'admin_profile', None)
        if user_profile is None or user_profile.is_active:
            return user
    return None


def _find_account_by_type(email, user_type):
    """Look up the account model instance and display name for admin/passenger/driver."""
    if user_type == 'admin':
        admin_user = _find_admin_by_email(email)
        return (admin_user, admin_user.username) if admin_user else (None, '')
    if user_type == 'passenger':
        passenger = PassengerUser.objects.filter(email__iexact=email).first()
        return (passenger, passenger.name) if passenger else (None, '')
    if user_type == 'driver':
        driver = Driver.objects.filter(email__iexact=email).first()
        return (driver, driver.name) if driver else (None, '')
    return None, ''


def _login_route_for_type(user_type):
    return {
        'admin': 'core:admin_login',
        'passenger': 'core:user_login',
        'driver': 'core:driver_login',
    }[user_type]


def _forgot_route_for_type(user_type):
    return {
        'admin': 'core:admin_forgot_password',
        'passenger': 'core:user_forgot_password',
        'driver': 'core:driver_forgot_password',
    }[user_type]


def _send_otp_email(email, display_name, otp, user_type):
    """Send the 6-digit OTP via Django's console email backend."""
    role_label = user_type.title()
    send_mail(
        subject=f'Taxi Booking System - {role_label} Password Reset OTP',
        message=(
            f'Hello {display_name},\n\n'
            f'Your 6-digit OTP for resetting your Taxi Booking System password is: {otp}\n\n'
            f'This OTP is valid for 10 minutes. If you did not request this, please ignore this email.'
        ),
        from_email='noreply@taxibooking.local',
        recipient_list=[email],
        fail_silently=False,
    )


def _clear_reset_session(request):
    """Remove password reset OTP state from the session."""
    for key in (
        'reset_otp',
        'reset_email',
        'reset_user_id',
        'reset_otp_created_at',
        'reset_verified',
        'otp_reset_email_admin',
        'otp_resend_at_admin',
    ):
        request.session.pop(key, None)


@never_cache
def admin_forgot_password(request):
    """Accept admin email, generate a 6-digit OTP via secrets, and send via console email."""
    form = AdminForgotPasswordForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        admin_user = _find_admin_by_email(email)

        if admin_user is None:
            form.add_error('email', 'No active administrator account was found with this email.')
        else:
            # Store hashed OTP in DB (invalidates older unused OTPs)
            _, otp = PasswordResetOTP.create_otp(email, 'admin')
            request.session['reset_otp'] = otp
            request.session['reset_email'] = email
            request.session['reset_user_id'] = admin_user.pk
            request.session['reset_otp_created_at'] = time.time()
            request.session['reset_verified'] = False
            request.session['otp_reset_email_admin'] = email
            request.session['otp_resend_at_admin'] = time.time()

            _send_otp_email(email, admin_user.username, otp, 'admin')
            messages.success(request, f'A 6-digit OTP has been sent to {_mask_email(email)} (check console output).')
            return redirect('core:admin_verify_otp')

    return render(request, 'core/forgot_password.html', {'form': form})


@never_cache
def admin_verify_otp(request):
    """Verify the 6-digit OTP stored in the session."""
    session_otp = request.session.get('reset_otp')
    reset_user_id = request.session.get('reset_user_id')
    created_at = request.session.get('reset_otp_created_at')
    reset_email = request.session.get('reset_email', '')

    if not session_otp or not reset_user_id or not created_at:
        messages.error(request, 'Please request a password reset OTP first.')
        return redirect('core:admin_forgot_password')

    if time.time() - float(created_at) > OTP_EXPIRY_SECONDS:
        _clear_reset_session(request)
        messages.error(request, 'Your OTP has expired. Please request a new one.')
        return redirect('core:admin_forgot_password')

    form = AdminVerifyOTPForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        entered_otp = form.cleaned_data['otp']
        if entered_otp != session_otp:
            form.add_error('otp', 'Invalid OTP. Please check the console email and try again.')
        else:
            request.session['reset_verified'] = True
            messages.success(request, 'OTP verified. You can now set a new password.')
            return redirect('core:admin_reset_password')

    latest_otp = PasswordResetOTP.objects.filter(
        email__iexact=reset_email, user_type='admin', is_used=False
    ).first()
    expires_in = latest_otp.remaining_seconds() if latest_otp else max(
        0, int(OTP_EXPIRY_SECONDS - (time.time() - float(created_at)))
    )

    return render(
        request,
        'core/verify_otp.html',
        {
            'form': form,
            'reset_email': reset_email,
            'masked_email': _mask_email(reset_email),
            'expires_in_seconds': expires_in,
            'resend_cooldown': _get_resend_cooldown(request, 'admin'),
            'user_type': 'admin',
        },
    )


@never_cache
def admin_reset_password(request):
    """Allow setting a new password after OTP verification."""
    reset_verified = request.session.get('reset_verified')
    reset_user_id = request.session.get('reset_user_id')

    if not reset_verified or not reset_user_id:
        messages.error(request, 'Please verify your OTP before resetting your password.')
        return redirect('core:admin_forgot_password')

    admin_user = User.objects.filter(pk=reset_user_id, is_active=True).first()
    if admin_user is None:
        _clear_reset_session(request)
        messages.error(request, 'Administrator account not found. Please start again.')
        return redirect('core:admin_forgot_password')

    form = AdminResetPasswordForm(
        request.POST if request.method == 'POST' else None,
        user=admin_user,
    )

    if request.method == 'POST' and form.is_valid():
        admin_user.set_password(form.cleaned_data['new_password'])
        admin_user.save(update_fields=['password'])
        _clear_reset_session(request)
        messages.success(request, 'Password reset successful. Please sign in with your new password.')
        return redirect('core:admin_login')

    return render(request, 'core/reset_password.html', {'form': form})


def _clear_user_reset_session(request):
    """Remove passenger password reset OTP state from the session."""
    for key in (
        'user_reset_otp',
        'user_reset_email',
        'user_reset_id',
        'user_reset_otp_created_at',
        'user_reset_verified',
        'otp_reset_email_passenger',
        'otp_resend_at_passenger',
    ):
        request.session.pop(key, None)


@never_cache
def user_forgot_password(request):
    """Accept passenger email, generate 6-digit OTP via secrets, and send via console email."""
    form = UserForgotPasswordForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        passenger = PassengerUser.objects.filter(email__iexact=email).first()

        if passenger is None:
            form.add_error('email', 'No registered user account was found with this email.')
        else:
            # Store hashed OTP in DB (invalidates older unused OTPs)
            _, otp = PasswordResetOTP.create_otp(email, 'passenger')
            request.session['user_reset_otp'] = otp
            request.session['user_reset_email'] = email
            request.session['user_reset_id'] = passenger.pk
            request.session['user_reset_otp_created_at'] = time.time()
            request.session['user_reset_verified'] = False
            request.session['otp_reset_email_passenger'] = email
            request.session['otp_resend_at_passenger'] = time.time()

            _send_otp_email(email, passenger.name, otp, 'passenger')
            messages.success(request, f'A 6-digit OTP has been sent to {_mask_email(email)} (check console output).')
            return redirect('core:user_verify_otp')

    return render(request, 'core/user_forgot_password.html', {'form': form})


@never_cache
def user_verify_otp(request):
    """Verify the 6-digit OTP stored in the passenger reset session."""
    session_otp = request.session.get('user_reset_otp')
    reset_user_id = request.session.get('user_reset_id')
    created_at = request.session.get('user_reset_otp_created_at')
    reset_email = request.session.get('user_reset_email', '')

    if not session_otp or not reset_user_id or not created_at:
        messages.error(request, 'Please request a password reset OTP first.')
        return redirect('core:user_forgot_password')

    if time.time() - float(created_at) > OTP_EXPIRY_SECONDS:
        _clear_user_reset_session(request)
        messages.error(request, 'Your OTP has expired. Please request a new one.')
        return redirect('core:user_forgot_password')

    form = UserVerifyOTPForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        entered_otp = form.cleaned_data['otp']
        if entered_otp != session_otp:
            form.add_error('otp', 'Invalid OTP. Please check the console email and try again.')
        else:
            request.session['user_reset_verified'] = True
            messages.success(request, 'OTP verified. You can now set a new password.')
            return redirect('core:user_reset_password')

    latest_otp = PasswordResetOTP.objects.filter(
        email__iexact=reset_email, user_type='passenger', is_used=False
    ).first()
    expires_in = latest_otp.remaining_seconds() if latest_otp else max(
        0, int(OTP_EXPIRY_SECONDS - (time.time() - float(created_at)))
    )

    return render(
        request,
        'core/user_verify_otp.html',
        {
            'form': form,
            'reset_email': reset_email,
            'masked_email': _mask_email(reset_email),
            'expires_in_seconds': expires_in,
            'resend_cooldown': _get_resend_cooldown(request, 'passenger'),
            'user_type': 'passenger',
        },
    )


@never_cache
def user_reset_password(request):
    """Allow setting a new passenger password after OTP verification."""
    reset_verified = request.session.get('user_reset_verified')
    reset_user_id = request.session.get('user_reset_id')

    if not reset_verified or not reset_user_id:
        messages.error(request, 'Please verify your OTP before resetting your password.')
        return redirect('core:user_forgot_password')

    passenger = PassengerUser.objects.filter(pk=reset_user_id).first()
    if passenger is None:
        _clear_user_reset_session(request)
        messages.error(request, 'User account not found. Please start again.')
        return redirect('core:user_forgot_password')

    form = UserResetPasswordForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        passenger.password = form.cleaned_data['new_password']
        passenger.save()
        _clear_user_reset_session(request)
        messages.success(request, 'Password reset successful. Please sign in with your new password.')
        return redirect('core:user_login')

    return render(request, 'core/user_reset_password.html', {'form': form})


@never_cache
def otp_password_reset(request, user_type):
    """Verify DB-backed OTP and update user password on a single page."""
    if user_type not in ('admin', 'passenger', 'driver'):
        raise Http404('Invalid account type.')

    fallback_map = {
        'admin': 'reset_email',
        'passenger': 'user_reset_email',
        'driver': 'driver_reset_email',
    }
    fallback_session_key = fallback_map[user_type]
    email = (
        request.session.get(f'otp_reset_email_{user_type}')
        or request.session.get(fallback_session_key)
        or request.GET.get('email', '')
    ).strip().lower()

    if not email:
        messages.error(request, 'Please request a password reset OTP first.')
        return redirect(_forgot_route_for_type(user_type))

    account, _ = _find_account_by_type(email, user_type)
    if account is None:
        messages.error(request, 'Account not found. Please start again.')
        return redirect(_forgot_route_for_type(user_type))

    otp_record = PasswordResetOTP.objects.filter(
        email__iexact=email,
        user_type=user_type,
    ).order_by('-created_at').first()

    form = OTPResetPasswordForm(
        request.POST if request.method == 'POST' else None,
        user=account if user_type == 'admin' else None,
    )

    if request.method == 'POST' and form.is_valid():
        if otp_record is None:
            form.add_error('otp', 'OTP not found. Please request a new OTP.')
        else:
            is_valid_otp, error_message = otp_record.verify_otp(form.cleaned_data['otp'])
            if not is_valid_otp:
                form.add_error('otp', error_message)
            else:
                new_password = form.cleaned_data['new_password']
                with transaction.atomic():
                    if user_type == 'admin':
                        account.set_password(new_password)
                        account.save(update_fields=['password'])
                        _clear_reset_session(request)
                    elif user_type == 'passenger':
                        # PassengerUser hashes raw passwords inside save()
                        account.password = new_password
                        account.save()
                        _clear_user_reset_session(request)
                    else:
                        # Driver hashes raw passwords inside save()
                        account.password = new_password
                        account.save()
                        _clear_driver_reset_session(request)

                    request.session.pop(f'otp_reset_email_{user_type}', None)
                    request.session.pop(f'otp_resend_at_{user_type}', None)

                    otp_record.is_used = True
                    otp_record.save(update_fields=['is_used'])

                messages.success(request, 'Password reset successful. Please sign in with your new password.')
                return redirect(_login_route_for_type(user_type))

    expires_in = otp_record.remaining_seconds() if (otp_record and not otp_record.is_used) else 0
    return render(
        request,
        'core/otp_reset_password.html',
        {
            'form': form,
            'user_type': user_type,
            'masked_email': _mask_email(email),
            'expires_in_seconds': expires_in,
            'resend_cooldown': _get_resend_cooldown(request, user_type),
            'login_url_name': _login_route_for_type(user_type),
            'forgot_url_name': _forgot_route_for_type(user_type),
        },
    )


@require_POST
@never_cache
def otp_resend(request, user_type):
    """Invalidate older unused OTPs, generate a fresh OTP, and email via console backend."""
    if user_type not in ('admin', 'passenger', 'driver'):
        raise Http404('Invalid account type.')

    fallback_map = {
        'admin': 'reset_email',
        'passenger': 'user_reset_email',
        'driver': 'driver_reset_email',
    }
    fallback_session_key = fallback_map[user_type]
    email = (
        request.session.get(f'otp_reset_email_{user_type}')
        or request.session.get(fallback_session_key)
        or ''
    ).strip().lower()

    if not email:
        messages.error(request, 'Please enter your email to request a new OTP.')
        return redirect(_forgot_route_for_type(user_type))

    account, display_name = _find_account_by_type(email, user_type)
    if account is None:
        messages.error(request, 'Account not found. Please start again.')
        return redirect(_forgot_route_for_type(user_type))

    _, new_otp = PasswordResetOTP.create_otp(email, user_type)
    request.session[f'otp_reset_email_{user_type}'] = email
    request.session[f'otp_resend_at_{user_type}'] = time.time()

    if user_type == 'admin' and request.session.get('reset_email'):
        request.session['reset_otp'] = new_otp
        request.session['reset_otp_created_at'] = time.time()
    elif user_type == 'passenger' and request.session.get('user_reset_email'):
        request.session['user_reset_otp'] = new_otp
        request.session['user_reset_otp_created_at'] = time.time()
    elif user_type == 'driver' and request.session.get('driver_reset_email'):
        request.session['driver_reset_otp'] = new_otp
        request.session['driver_reset_otp_created_at'] = time.time()

    _send_otp_email(email, display_name, new_otp, user_type)
    messages.success(request, f'A new 6-digit OTP has been sent to {_mask_email(email)} (check console output).')

    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('core:otp_password_reset', user_type=user_type)


def _get_logged_in_driver(request):
    """Return the logged-in Driver from session, or None."""
    driver_id = request.session.get('driver_id')
    if not driver_id:
        return None
    return Driver.objects.filter(pk=driver_id).first()


def driver_login_required(view_func):
    """Decorator to protect driver-only views using session['driver_id']."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        driver = _get_logged_in_driver(request)
        if driver is None:
            request.session.pop('driver_id', None)
            messages.error(request, 'Please sign in to access your driver dashboard.')
            return redirect('core:driver_login')
        request.driver = driver
        return view_func(request, *args, **kwargs)

    return _wrapped


@never_cache
def driver_register(request):
    """Handle public driver registration and redirect to driver login."""
    form = DriverRegistrationForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'Driver account registered successfully! Please sign in.')
            return redirect('core:driver_login')
        messages.error(request, 'Registration failed. Please fix the errors below.')

    return render(request, 'core/driver_register.html', {'form': form})


@never_cache
def driver_login(request):
    """Authenticate Driver by email + password and store driver_id in session."""
    if _get_logged_in_driver(request) is not None:
        return redirect('core:driver_dashboard')

    form = DriverLoginForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        password = form.cleaned_data['password']
        driver = Driver.objects.filter(email__iexact=email).first()

        if driver is None or not check_password(password, driver.password):
            form.add_error(None, 'Invalid email or password.')
        else:
            request.session['driver_id'] = driver.pk
            request.session.cycle_key()  # Rotate session key on login for security
            messages.success(request, f'Welcome back, {driver.name}!')
            return redirect('core:driver_dashboard')

    return render(request, 'core/driver_login.html', {'form': form})


@never_cache
@driver_login_required
def driver_dashboard(request):
    """Render the session-protected driver dashboard."""
    parts = [part[0].upper() for part in request.driver.name.split() if part][:2]
    driver_initials = ''.join(parts) or 'DR'
    return render(
        request,
        'core/driver_dashboard.html',
        {'driver': request.driver, 'driver_initials': driver_initials},
    )


@require_POST
def driver_logout(request):
    """Sign out the current driver and redirect to driver login."""
    request.session.pop('driver_id', None)
    messages.success(request, 'You have been signed out successfully.')
    return redirect('core:driver_login')


def _clear_driver_reset_session(request):
    """Remove driver password reset OTP state from the session."""
    for key in (
        'driver_reset_otp',
        'driver_reset_email',
        'driver_reset_id',
        'driver_reset_otp_created_at',
        'driver_reset_verified',
        'otp_reset_email_driver',
        'otp_resend_at_driver',
    ):
        request.session.pop(key, None)


@never_cache
def driver_forgot_password(request):
    """Accept driver email, generate 6-digit OTP via secrets, and send via console email."""
    form = DriverForgotPasswordForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        driver = Driver.objects.filter(email__iexact=email).first()

        if driver is None:
            form.add_error('email', 'No registered driver account was found with this email.')
        else:
            # Store hashed OTP in DB using secrets.randbelow and save session keys
            _, otp = PasswordResetOTP.create_otp(email, 'driver')
            request.session['driver_reset_otp'] = otp
            request.session['driver_reset_email'] = email
            request.session['driver_reset_id'] = driver.pk
            request.session['driver_reset_otp_created_at'] = time.time()
            request.session['driver_reset_verified'] = False
            request.session['otp_reset_email_driver'] = email
            request.session['otp_resend_at_driver'] = time.time()

            _send_otp_email(email, driver.name, otp, 'driver')
            messages.success(request, f'A 6-digit OTP has been sent to {_mask_email(email)} (check console output).')
            return redirect('core:driver_verify_otp')

    return render(request, 'core/driver_forgot_password.html', {'form': form})


@never_cache
def driver_verify_otp(request):
    """Verify the 6-digit OTP stored in the driver reset session."""
    session_otp = request.session.get('driver_reset_otp')
    reset_driver_id = request.session.get('driver_reset_id')
    created_at = request.session.get('driver_reset_otp_created_at')
    reset_email = request.session.get('driver_reset_email', '')

    if not session_otp or not reset_driver_id or not created_at:
        messages.error(request, 'Please request a password reset OTP first.')
        return redirect('core:driver_forgot_password')

    if time.time() - float(created_at) > OTP_EXPIRY_SECONDS:
        _clear_driver_reset_session(request)
        messages.error(request, 'Your OTP has expired. Please request a new one.')
        return redirect('core:driver_forgot_password')

    form = DriverVerifyOTPForm(request.POST if request.method == 'POST' else None)

    latest_otp = PasswordResetOTP.objects.filter(
        email__iexact=reset_email, user_type='driver'
    ).order_by('-created_at').first()

    if request.method == 'POST' and form.is_valid():
        entered_otp = form.cleaned_data['otp']
        if latest_otp is not None:
            is_valid_otp, error_message = latest_otp.verify_otp(entered_otp)
            if not is_valid_otp:
                form.add_error('otp', error_message)
            else:
                request.session['driver_reset_verified'] = True
                messages.success(request, 'OTP verified. You can now set a new password.')
                return redirect('core:driver_reset_password')
        elif entered_otp != session_otp:
            form.add_error('otp', 'Invalid OTP. Please check the console email and try again.')
        else:
            request.session['driver_reset_verified'] = True
            messages.success(request, 'OTP verified. You can now set a new password.')
            return redirect('core:driver_reset_password')

    if latest_otp is not None:
        expires_in = latest_otp.remaining_seconds() if not latest_otp.is_used else 0
    else:
        expires_in = max(0, int(OTP_EXPIRY_SECONDS - (time.time() - float(created_at))))

    return render(
        request,
        'core/driver_verify_otp.html',
        {
            'form': form,
            'reset_email': reset_email,
            'masked_email': _mask_email(reset_email),
            'expires_in_seconds': expires_in,
            'resend_cooldown': _get_resend_cooldown(request, 'driver'),
            'user_type': 'driver',
        },
    )


@never_cache
def driver_reset_password(request):
    """Allow setting a new driver password after OTP verification."""
    reset_verified = request.session.get('driver_reset_verified')
    reset_driver_id = request.session.get('driver_reset_id')

    if not reset_verified or not reset_driver_id:
        messages.error(request, 'Please verify your OTP before resetting your password.')
        return redirect('core:driver_forgot_password')

    driver = Driver.objects.filter(pk=reset_driver_id).first()
    if driver is None:
        _clear_driver_reset_session(request)
        messages.error(request, 'Driver account not found. Please start again.')
        return redirect('core:driver_forgot_password')

    form = DriverResetPasswordForm(request.POST if request.method == 'POST' else None)

    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            # Driver.save() hashes the raw password automatically
            driver.password = form.cleaned_data['new_password']
            driver.save()
            PasswordResetOTP.objects.filter(
                email__iexact=driver.email,
                user_type='driver',
                is_used=False,
            ).update(is_used=True)
            _clear_driver_reset_session(request)

        messages.success(request, 'Password reset successful. Please sign in with your new password.')
        return redirect('core:driver_login')

    return render(request, 'core/driver_reset_password.html', {'form': form})
