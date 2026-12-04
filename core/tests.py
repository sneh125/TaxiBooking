from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AdminProfile, PasswordResetOTP
from driver.models import Driver
from user.models import User as PassengerUser

User = get_user_model()


class AdminLoginTests(TestCase):
    """Tests for the manual administrator login flow in the core app."""

    def setUp(self):
        self.login_url = reverse('core:admin_login')
        self.dashboard_url = reverse('core:admin_dashboard')
        self.logout_url = reverse('core:admin_logout')
        self.home_url = reverse('core:home')

        self.admin_user = User.objects.create_superuser(
            username='adminuser',
            email='admin@example.com',
            password='AdminStrongPassword123!',
        )
        self.regular_user = User.objects.create_user(
            username='regularuser',
            email='user@example.com',
            password='UserStrongPassword123!',
        )

    def test_home_redirects_to_login(self):
        response = self.client.get(self.home_url)
        self.assertRedirects(response, self.login_url)

    def test_login_page_renders_correctly(self):
        response = self.client.get(self.login_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/login.html')
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'id="togglePassword"')
        self.assertContains(response, reverse('core:admin_register'))

    def test_empty_login_submission_shows_validation_errors(self):
        response = self.client.post(self.login_url, {'username': '', 'password': ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter your username.')
        self.assertContains(response, 'Please enter your password.')

    def test_invalid_credentials_show_error_message(self):
        response = self.client.post(
            self.login_url,
            {'username': 'adminuser', 'password': 'WrongPassword!'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password. Please try again.')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_non_admin_user_cannot_login(self):
        response = self.client.post(
            self.login_url,
            {'username': 'regularuser', 'password': 'UserStrongPassword123!'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'Access denied. Administrator privileges are required to sign in.',
        )
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_valid_admin_login_redirects_to_dashboard(self):
        response = self.client.post(
            self.login_url,
            {'username': 'adminuser', 'password': 'AdminStrongPassword123!'},
            follow=True,
        )
        self.assertRedirects(response, self.dashboard_url)
        self.assertTemplateUsed(response, 'core/dashboard.html')
        self.assertContains(response, 'adminuser')
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_unauthenticated_dashboard_access_redirects_to_login(self):
        response = self.client.get(self.dashboard_url)
        self.assertRedirects(response, f'{self.login_url}?next={self.dashboard_url}')

    def test_authenticated_admin_visiting_login_redirects_to_dashboard(self):
        self.client.force_login(self.admin_user)
        response = self.client.get(self.login_url)
        self.assertRedirects(response, self.dashboard_url)

    def test_admin_logout_redirects_to_login(self):
        self.client.force_login(self.admin_user)
        response = self.client.post(self.logout_url, follow=True)
        self.assertRedirects(response, self.login_url)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertContains(response, 'You have been signed out successfully.')


class AdminRegistrationAndDashboardTests(TestCase):
    """Tests for Task 5 (Admin Dashboard) and Task 6 (Manual Admin Registration)."""

    def setUp(self):
        self.register_url = reverse('core:admin_register')
        self.login_url = reverse('core:admin_login')
        self.dashboard_url = reverse('core:admin_dashboard')

        self.existing_user = User.objects.create_user(
            username='existingadmin',
            email='existing@example.com',
            password='StrongPassword123!',
            is_staff=True,
        )
        AdminProfile.objects.create(
            user=self.existing_user,
            full_name='Existing Admin',
            email='existing@example.com',
        )

    def test_register_page_renders_all_fields(self):
        response = self.client.get(self.register_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/register.html')
        self.assertContains(response, 'name="full_name"')
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'name="confirm_password"')

    def test_register_empty_submission_shows_required_errors(self):
        response = self.client.post(self.register_url, {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter your full name.')
        self.assertContains(response, 'Please choose a username.')
        self.assertContains(response, 'Please enter your email address.')
        self.assertContains(response, 'Please enter a password.')
        self.assertContains(response, 'Please confirm your password.')

    def test_register_mismatched_passwords_rejected(self):
        response = self.client.post(
            self.register_url,
            {
                'full_name': 'New Admin',
                'username': 'newadmin',
                'email': 'newadmin@example.com',
                'password': 'StrongPassword123!',
                'confirm_password': 'DifferentPassword123!',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Passwords do not match.')
        self.assertFalse(User.objects.filter(username='newadmin').exists())

    def test_register_duplicate_username_rejected(self):
        response = self.client.post(
            self.register_url,
            {
                'full_name': 'Another Admin',
                'username': 'ExistingAdmin',
                'email': 'unique@example.com',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This username is already taken.')

    def test_register_duplicate_email_rejected(self):
        response = self.client.post(
            self.register_url,
            {
                'full_name': 'Another Admin',
                'username': 'uniqueadmin',
                'email': 'EXISTING@example.com',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with this email address already exists.')

    def test_valid_registration_creates_hashed_user_and_profile_and_allows_login(self):
        response = self.client.post(
            self.register_url,
            {
                'full_name': 'Sneh Prajapati',
                'username': 'snehadmin',
                'email': 'sneh@example.com',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            },
            follow=True,
        )
        self.assertRedirects(response, self.login_url)
        self.assertContains(response, 'Admin account registered successfully. Please sign in.')

        user = User.objects.get(username='snehadmin')
        self.assertTrue(user.is_staff)
        self.assertNotEqual(user.password, 'StrongPassword123!')
        self.assertTrue(user.check_password('StrongPassword123!'))

        profile = AdminProfile.objects.get(user=user)
        self.assertEqual(profile.full_name, 'Sneh Prajapati')
        self.assertEqual(profile.email, 'sneh@example.com')

        login_response = self.client.post(
            self.login_url,
            {'username': 'snehadmin', 'password': 'StrongPassword123!'},
            follow=True,
        )
        self.assertRedirects(login_response, self.dashboard_url)
        self.assertTemplateUsed(login_response, 'core/dashboard.html')
        self.assertContains(login_response, 'Welcome, Sneh Prajapati')
        self.assertContains(login_response, 'Total Users')
        self.assertContains(login_response, 'Total Drivers')
        self.assertContains(login_response, 'Total Taxi Bookings')
        self.assertContains(login_response, 'sneh@example.com')
        self.assertEqual(login_response.context['total_users'], PassengerUser.objects.count())
        self.assertEqual(login_response.context['total_admins'], AdminProfile.objects.count())


class AdminForgotPasswordOTPTests(TestCase):
    """Tests for Tasks 7, 8, and 9 (Forgot Password, random OTP, console email)."""

    def setUp(self):
        self.forgot_url = reverse('core:admin_forgot_password')
        self.verify_url = reverse('core:admin_verify_otp')
        self.reset_url = reverse('core:admin_reset_password')
        self.login_url = reverse('core:admin_login')

        self.admin_user = User.objects.create_user(
            username='otpadmin',
            email='otpadmin@example.com',
            password='OldStrongPassword123!',
            is_staff=True,
        )
        AdminProfile.objects.create(
            user=self.admin_user,
            full_name='OTP Admin',
            email='otpadmin@example.com',
        )

    def test_forgot_password_page_renders_email_field(self):
        response = self.client.get(self.forgot_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/forgot_password.html')
        self.assertContains(response, 'name="email"')

    def test_unknown_email_shows_error_and_sends_no_email(self):
        response = self.client.post(self.forgot_url, {'email': 'unknown@example.com'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No active administrator account was found with this email.')
        self.assertEqual(len(mail.outbox), 0)

    def test_full_otp_password_reset_flow(self):
        response = self.client.post(
            self.forgot_url,
            {'email': 'otpadmin@example.com'},
            follow=True,
        )
        self.assertRedirects(response, self.verify_url)
        self.assertEqual(len(mail.outbox), 1)

        otp = self.client.session.get('reset_otp')
        self.assertIsNotNone(otp)
        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())
        self.assertIn(otp, mail.outbox[0].body)

        bad_otp_response = self.client.post(self.verify_url, {'otp': '000000' if otp != '000000' else '111111'})
        self.assertEqual(bad_otp_response.status_code, 200)
        self.assertContains(bad_otp_response, 'Invalid OTP.')

        good_otp_response = self.client.post(self.verify_url, {'otp': otp}, follow=True)
        self.assertRedirects(good_otp_response, self.reset_url)

        reset_response = self.client.post(
            self.reset_url,
            {
                'new_password': 'NewStrongPassword456!',
                'confirm_password': 'NewStrongPassword456!',
            },
            follow=True,
        )
        self.assertRedirects(reset_response, self.login_url)
        self.assertContains(reset_response, 'Password reset successful.')
        self.assertIsNone(self.client.session.get('reset_otp'))

        login_response = self.client.post(
            self.login_url,
            {'username': 'otpadmin', 'password': 'NewStrongPassword456!'},
            follow=True,
        )
        self.assertRedirects(login_response, reverse('core:admin_dashboard'))


class BootstrapDashboardAndUserManagementTests(TestCase):
    """Tests for Tasks 11-17 (Bootstrap navbar, placeholder views, User model, User CRUD)."""

    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username='bossadmin',
            email='boss@example.com',
            password='BossPassword123!',
        )
        self.client.force_login(self.admin_user)

    def test_dashboard_has_bootstrap_navbar_options_and_profile_image(self):
        response = self.client.get(reverse('core:admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'bootstrap.min.css')
        self.assertContains(response, 'bootstrap-icons.min.css')
        self.assertContains(response, 'admin-avatar.svg')
        self.assertContains(response, '<span>Dashboard</span>')
        self.assertContains(response, '<span>Drivers</span>')
        self.assertContains(response, '<span>Users</span>')
        self.assertContains(response, '<span>Bookings</span>')
        self.assertContains(response, '<span>Logout</span>')

    def test_placeholder_views_render(self):
        for route in ('core:drivers_placeholder', 'core:users_placeholder', 'core:bookings_placeholder'):
            response = self.client.get(reverse(route))
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, 'core/placeholder.html')

    def test_user_create_list_edit_delete(self):
        list_url = reverse('core:user_list')
        create_res = self.client.post(
            list_url,
            {
                'name': 'Rahul Patel',
                'email': 'rahul@example.com',
                'mobile': '9876543210',
                'password': 'UserPass123!',
            },
            follow=True,
        )
        self.assertRedirects(create_res, list_url)
        self.assertContains(create_res, 'Rahul Patel')

        passenger = PassengerUser.objects.get(email='rahul@example.com')
        self.assertNotEqual(passenger.password, 'UserPass123!')

        edit_url = reverse('core:user_edit', args=[passenger.id])
        edit_res = self.client.post(
            edit_url,
            {
                'name': 'Rahul K Patel',
                'email': 'rahul@example.com',
                'mobile': '9998887776',
                'password': '',
            },
            follow=True,
        )
        self.assertRedirects(edit_res, list_url)
        self.assertContains(edit_res, 'Rahul K Patel')

        delete_url = reverse('core:user_delete', args=[passenger.id])
        delete_res = self.client.post(delete_url, follow=True)
        self.assertRedirects(delete_res, list_url)
        self.assertFalse(PassengerUser.objects.filter(pk=passenger.id).exists())

    def test_user_detail_and_search_by_name_or_email(self):
        u1 = PassengerUser.objects.create(
            name='Aarav Mehta',
            email='aarav@example.com',
            mobile='9876500001',
            password='UserPass123!',
        )
        u2 = PassengerUser.objects.create(
            name='Priya Shah',
            email='priya@example.com',
            mobile='9876500002',
            password='UserPass123!',
        )

        detail_res = self.client.get(reverse('core:user_detail', args=[u1.id]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertTemplateUsed(detail_res, 'core/user_detail.html')
        self.assertContains(detail_res, 'Aarav Mehta')
        self.assertContains(detail_res, 'aarav@example.com')
        self.assertContains(detail_res, '9876500001')

        list_url = reverse('core:user_list')
        search_by_name = self.client.get(list_url, {'q': 'Aarav'})
        self.assertContains(search_by_name, 'Aarav Mehta')
        self.assertNotContains(search_by_name, 'Priya Shah')

        search_by_email = self.client.get(list_url, {'q': 'priya@example.com'})
        self.assertContains(search_by_email, 'Priya Shah')
        self.assertNotContains(search_by_email, 'Aarav Mehta')


class DriverManagementTests(TestCase):
    """Tests for Tasks 21-25 (Driver model, listing, search, profile, booking history placeholder, delete)."""

    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username='driveradmin',
            email='driveradmin@example.com',
            password='AdminPassword123!',
        )
        self.driver_list_url = reverse('core:driver_list')

    def test_unauthenticated_driver_list_redirects_to_login(self):
        response = self.client.get(self.driver_list_url)
        self.assertRedirects(response, f"{reverse('core:admin_login')}?next={self.driver_list_url}")

    def test_driver_create_list_search_detail_and_delete(self):
        self.client.force_login(self.admin_user)

        create_res = self.client.post(
            self.driver_list_url,
            {
                'name': 'Vikram Desai',
                'email': 'vikram@example.com',
                'license_number': 'GJ01-2026-1001',
                'mobile': '9898011223',
                'password': 'DriverPass123!',
            },
            follow=True,
        )
        self.assertRedirects(create_res, self.driver_list_url)
        self.assertContains(create_res, 'Vikram Desai')
        self.assertContains(create_res, 'GJ01-2026-1001')

        driver = Driver.objects.get(email='vikram@example.com')
        self.assertNotEqual(driver.password, 'DriverPass123!')

        dash_res = self.client.get(reverse('core:admin_dashboard'))
        self.assertEqual(dash_res.context['total_drivers'], 1)

        Driver.objects.create(
            name='Karan Joshi',
            email='karan@example.com',
            license_number='GJ05-2026-2002',
            mobile='9898099887',
            password='DriverPass123!',
        )

        search_res = self.client.get(self.driver_list_url, {'q': 'GJ01-2026-1001'})
        self.assertContains(search_res, 'Vikram Desai')
        self.assertNotContains(search_res, 'Karan Joshi')

        detail_res = self.client.get(reverse('core:driver_detail', args=[driver.id]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertTemplateUsed(detail_res, 'core/driver_detail.html')
        self.assertContains(detail_res, 'Vikram Desai')
        self.assertContains(detail_res, 'No Booking History Yet')

        delete_res = self.client.post(reverse('core:driver_delete', args=[driver.id]), follow=True)
        self.assertRedirects(delete_res, self.driver_list_url)
        self.assertFalse(Driver.objects.filter(pk=driver.id).exists())


class UserRegistrationTests(TestCase):
    """Tests for Task 26 (Public User registration page with name, email, phone, password)."""

    def setUp(self):
        self.register_url = reverse('core:user_register')

    def test_user_registration_page_renders_required_fields(self):
        response = self.client.get(self.register_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/user_register.html')
        self.assertContains(response, 'name="name"')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="phone"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'data-toggle-password="id_user_password"')

    def test_valid_user_registration_creates_hashed_passenger(self):
        response = self.client.post(
            self.register_url,
            {
                'name': 'Neha Trivedi',
                'email': 'neha@example.com',
                'phone': '9123456789',
                'password': 'NehaStrongPass123!',
            },
            follow=True,
        )
        self.assertRedirects(response, reverse('core:user_login'))
        self.assertContains(response, 'Account registered successfully! Please sign in.')

        user = PassengerUser.objects.get(email='neha@example.com')
        self.assertEqual(user.name, 'Neha Trivedi')
        self.assertEqual(user.mobile, '9123456789')
        self.assertNotEqual(user.password, 'NehaStrongPass123!')

    def test_duplicate_email_and_empty_submission_rejected(self):
        PassengerUser.objects.create(
            name='Existing User',
            email='dup@example.com',
            mobile='9000011111',
            password='UserPass123!',
        )
        empty_res = self.client.post(self.register_url, {})
        self.assertEqual(empty_res.status_code, 200)
        self.assertContains(empty_res, 'Please enter your name.')
        self.assertContains(empty_res, 'Please enter your phone number.')

        dup_res = self.client.post(
            self.register_url,
            {
                'name': 'New User',
                'email': 'DUP@example.com',
                'phone': '9000022222',
                'password': 'StrongUserPass123!',
            },
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertContains(dup_res, 'A user with this email address is already registered.')

    def test_invalid_name_and_phone_rejected(self):
        res = self.client.post(
            self.register_url,
            {
                'name': 'A',
                'email': 'validuser@example.com',
                'phone': 'abc123',
                'password': 'StrongUserPass123!',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Name must be at least 2 characters long.')
        self.assertContains(res, 'Please enter a valid 10 to 15 digit phone number.')
        self.assertFalse(PassengerUser.objects.filter(email='validuser@example.com').exists())


class UserLoginAndDashboardTests(TestCase):
    """Tests for Passenger User login, dashboard, and logout."""

    def setUp(self):
        self.login_url = reverse('core:user_login')
        self.dashboard_url = reverse('core:user_dashboard')
        self.logout_url = reverse('core:user_logout')

        self.passenger = PassengerUser.objects.create(
            name='Riya Sharma',
            email='riya@example.com',
            mobile='9876543211',
            password='RiyaStrongPass123!',
        )

    def test_user_login_page_renders_fields_and_toggle(self):
        response = self.client.get(self.login_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/user_login.html')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, 'data-toggle-password="id_user_login_password"')

    def test_unauthenticated_user_dashboard_redirects_to_user_login(self):
        response = self.client.get(self.dashboard_url)
        self.assertRedirects(response, self.login_url)

    def test_invalid_user_credentials_show_error(self):
        response = self.client.post(
            self.login_url,
            {'email': 'riya@example.com', 'password': 'WrongPassword!'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid email or password. Please try again.')
        self.assertIsNone(self.client.session.get('passenger_user_id'))

    def test_valid_user_login_redirects_to_dashboard_and_logout_clears_session(self):
        login_res = self.client.post(
            self.login_url,
            {'email': 'RIYA@example.com', 'password': 'RiyaStrongPass123!'},
            follow=True,
        )
        self.assertRedirects(login_res, self.dashboard_url)
        self.assertTemplateUsed(login_res, 'core/user_dashboard.html')
        self.assertContains(login_res, 'Welcome, Riya Sharma')
        self.assertContains(login_res, 'riya@example.com')
        self.assertContains(login_res, '9876543211')
        self.assertEqual(self.client.session.get('passenger_user_id'), self.passenger.pk)

        logout_res = self.client.post(self.logout_url, follow=True)
        self.assertRedirects(logout_res, self.login_url)
        self.assertIsNone(self.client.session.get('passenger_user_id'))
        self.assertContains(logout_res, 'You have been signed out successfully.')


class UserForgotPasswordOTPTests(TestCase):
    """Tests for Passenger User Forgot Password, random OTP, console email, and Password Reset."""

    def setUp(self):
        self.forgot_url = reverse('core:user_forgot_password')
        self.verify_url = reverse('core:user_verify_otp')
        self.reset_url = reverse('core:user_reset_password')
        self.login_url = reverse('core:user_login')

        self.passenger = PassengerUser.objects.create(
            name='Kavita Patel',
            email='kavita@example.com',
            mobile='9876543219',
            password='OldUserPass123!',
        )

    def test_user_forgot_password_renders_email_field(self):
        response = self.client.get(self.forgot_url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/user_forgot_password.html')
        self.assertContains(response, 'name="email"')

    def test_unknown_user_email_shows_error_and_sends_no_email(self):
        response = self.client.post(self.forgot_url, {'email': 'missing@example.com'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No registered user account was found with this email.')
        self.assertEqual(len(mail.outbox), 0)

    def test_full_user_otp_password_reset_flow(self):
        response = self.client.post(
            self.forgot_url,
            {'email': 'kavita@example.com'},
            follow=True,
        )
        self.assertRedirects(response, self.verify_url)
        self.assertEqual(len(mail.outbox), 1)

        otp = self.client.session.get('user_reset_otp')
        self.assertIsNotNone(otp)
        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())
        self.assertIn(otp, mail.outbox[0].body)

        bad_otp_res = self.client.post(self.verify_url, {'otp': '000000' if otp != '000000' else '111111'})
        self.assertEqual(bad_otp_res.status_code, 200)
        self.assertContains(bad_otp_res, 'Invalid OTP.')

        good_otp_res = self.client.post(self.verify_url, {'otp': otp}, follow=True)
        self.assertRedirects(good_otp_res, self.reset_url)

        reset_res = self.client.post(
            self.reset_url,
            {
                'new_password': 'NewUserPass456!',
                'confirm_password': 'NewUserPass456!',
            },
            follow=True,
        )
        self.assertRedirects(reset_res, self.login_url)
        self.assertContains(reset_res, 'Password reset successful.')
        self.assertIsNone(self.client.session.get('user_reset_otp'))

        login_res = self.client.post(
            self.login_url,
            {'email': 'kavita@example.com', 'password': 'NewUserPass456!'},
            follow=True,
        )
        self.assertRedirects(login_res, reverse('core:user_dashboard'))


class PasswordResetOTPTests(TestCase):
    """Tests for DB-backed PasswordResetOTP, combined reset view, and UI requirements."""

    def setUp(self):
        self.passenger = PassengerUser.objects.create(
            name='Rahul Desai',
            email='rahul.desai@gmail.com',
            mobile='9876501234',
            password='OldPassengerPass123!',
        )
        self.admin_user = User.objects.create_superuser(
            username='resetadmin',
            email='resetadmin@gmail.com',
            password='OldAdminPass123!',
        )
        self.passenger_reset_url = reverse('core:otp_password_reset', args=['passenger'])
        self.admin_reset_url = reverse('core:otp_password_reset', args=['admin'])

    def test_otp_stored_hashed_with_timestamp_and_invalidates_older_otps(self):
        first_otp, raw_one = PasswordResetOTP.create_otp('rahul.desai@gmail.com', 'passenger')
        self.assertIsNotNone(first_otp.created_at)
        self.assertNotEqual(first_otp.otp_hash, raw_one)
        self.assertAlmostEqual(
            (first_otp.expires_at - first_otp.created_at).total_seconds(),
            600,
            delta=5,
        )

        second_otp, raw_two = PasswordResetOTP.create_otp('rahul.desai@gmail.com', 'passenger')
        first_otp.refresh_from_db()
        self.assertTrue(first_otp.is_used)
        self.assertFalse(second_otp.is_used)
        self.assertEqual(len(raw_two), 6)
        self.assertTrue(raw_two.isdigit())

    def test_expired_otp_rejected(self):
        otp_obj, raw_otp = PasswordResetOTP.create_otp('rahul.desai@gmail.com', 'passenger')
        otp_obj.expires_at = timezone.now() - timedelta(minutes=1)
        otp_obj.save(update_fields=['expires_at'])

        session = self.client.session
        session['otp_reset_email_passenger'] = 'rahul.desai@gmail.com'
        session.save()

        res = self.client.post(
            self.passenger_reset_url,
            {
                'otp': raw_otp,
                'new_password': 'StrongNewPass123!',
                'confirm_password': 'StrongNewPass123!',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'OTP expired')

    def test_wrong_otp_rejected_and_locks_after_5_attempts(self):
        otp_obj, raw_otp = PasswordResetOTP.create_otp('rahul.desai@gmail.com', 'passenger')
        wrong_otp = '000000' if raw_otp != '000000' else '111111'

        session = self.client.session
        session['otp_reset_email_passenger'] = 'rahul.desai@gmail.com'
        session.save()

        for attempt_num in range(1, 5):
            res = self.client.post(
                self.passenger_reset_url,
                {
                    'otp': wrong_otp,
                    'new_password': 'StrongNewPass123!',
                    'confirm_password': 'StrongNewPass123!',
                },
            )
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, 'Invalid OTP')
            otp_obj.refresh_from_db()
            self.assertEqual(otp_obj.attempts, attempt_num)

        fifth_res = self.client.post(
            self.passenger_reset_url,
            {
                'otp': wrong_otp,
                'new_password': 'StrongNewPass123!',
                'confirm_password': 'StrongNewPass123!',
            },
        )
        self.assertContains(fifth_res, 'Too many attempts')
        otp_obj.refresh_from_db()
        self.assertTrue(otp_obj.is_used)

    def test_successful_passenger_reset_and_used_otp_cannot_be_reused(self):
        self.client.post(
            reverse('core:user_forgot_password'),
            {'email': 'rahul.desai@gmail.com'},
        )
        otp_obj = PasswordResetOTP.objects.filter(
            email='rahul.desai@gmail.com', user_type='passenger', is_used=False
        ).first()
        raw_otp = self.client.session.get('user_reset_otp')
        self.assertIsNotNone(otp_obj)

        get_res = self.client.get(self.passenger_reset_url)
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, 'ra***@gmail.com')
        self.assertContains(get_res, 'tb-otp-box')

        reset_res = self.client.post(
            self.passenger_reset_url,
            {
                'otp': raw_otp,
                'new_password': 'FreshStrongPass789!',
                'confirm_password': 'FreshStrongPass789!',
            },
            follow=True,
        )
        self.assertRedirects(reset_res, reverse('core:user_login'))
        self.assertContains(reset_res, 'Password reset successful.')

        otp_obj.refresh_from_db()
        self.assertTrue(otp_obj.is_used)

        login_res = self.client.post(
            reverse('core:user_login'),
            {'email': 'rahul.desai@gmail.com', 'password': 'FreshStrongPass789!'},
            follow=True,
        )
        self.assertRedirects(login_res, reverse('core:user_dashboard'))

        # Reusing the already-used OTP must be rejected
        session = self.client.session
        session['otp_reset_email_passenger'] = 'rahul.desai@gmail.com'
        session.save()
        reuse_res = self.client.post(
            self.passenger_reset_url,
            {
                'otp': raw_otp,
                'new_password': 'AnotherStrongPass789!',
                'confirm_password': 'AnotherStrongPass789!',
            },
        )
        self.assertContains(reuse_res, 'OTP already used')

    def test_successful_admin_reset_and_resend_otp(self):
        otp_obj, raw_otp = PasswordResetOTP.create_otp('resetadmin@gmail.com', 'admin')
        session = self.client.session
        session['otp_reset_email_admin'] = 'resetadmin@gmail.com'
        session.save()

        resend_res = self.client.post(
            reverse('core:otp_resend', args=['admin']),
            follow=True,
        )
        self.assertRedirects(resend_res, self.admin_reset_url)
        self.assertEqual(len(mail.outbox), 1)
        otp_obj.refresh_from_db()
        self.assertTrue(otp_obj.is_used)

        # Extract 6-digit OTP from the console email body
        import re
        match = re.search(r'\b(\d{6})\b', mail.outbox[0].body)
        self.assertIsNotNone(match)
        new_raw_otp = match.group(1)

        reset_res = self.client.post(
            self.admin_reset_url,
            {
                'otp': new_raw_otp,
                'new_password': 'NewAdminStrongPass999!',
                'confirm_password': 'NewAdminStrongPass999!',
            },
            follow=True,
        )
        self.assertRedirects(reset_res, reverse('core:admin_login'))

        login_res = self.client.post(
            reverse('core:admin_login'),
            {'username': 'resetadmin', 'password': 'NewAdminStrongPass999!'},
            follow=True,
        )
        self.assertRedirects(login_res, reverse('core:admin_dashboard'))


class DriverAuthTests(TestCase):
    """Tests for Driver registration, validation, session login, dashboard, and logout."""

    def setUp(self):
        self.register_url = reverse('core:driver_register')
        self.login_url = reverse('core:driver_login')
        self.dashboard_url = reverse('core:driver_dashboard')
        self.logout_url = reverse('core:driver_logout')

    def test_valid_driver_registration_stores_hashed_password_and_redirects_to_login(self):
        res = self.client.post(
            self.register_url,
            {
                'name': 'Mahesh Solanki',
                'email': 'MAHESH@example.com',
                'license_number': 'gj01 2026 9988',
                'phone': '+91 98765-43210',
                'password': 'DriverStrongPass123!',
                'confirm_password': 'DriverStrongPass123!',
            },
            follow=True,
        )
        self.assertRedirects(res, self.login_url)
        self.assertContains(res, 'Driver account registered successfully! Please sign in.')

        driver = Driver.objects.get(email='mahesh@example.com')
        self.assertEqual(driver.name, 'Mahesh Solanki')
        self.assertEqual(driver.license_number, 'GJ0120269988')
        self.assertEqual(driver.mobile, '+919876543210')
        self.assertNotEqual(driver.password, 'DriverStrongPass123!')

    def test_driver_registration_rejects_duplicate_email_license_invalid_phone_and_mismatch(self):
        Driver.objects.create(
            name='Existing Driver',
            email='taken@example.com',
            license_number='GJ01-2026-1111',
            mobile='9876543210',
            password='DriverStrongPass123!',
        )

        dup_email_res = self.client.post(
            self.register_url,
            {
                'name': 'Another Driver',
                'email': 'TAKEN@example.com',
                'license_number': 'GJ01-2026-2222',
                'phone': '9876500001',
                'password': 'DriverStrongPass123!',
                'confirm_password': 'DriverStrongPass123!',
            },
        )
        self.assertContains(dup_email_res, 'A driver with this email address is already registered.')

        dup_license_res = self.client.post(
            self.register_url,
            {
                'name': 'Another Driver',
                'email': 'fresh@example.com',
                'license_number': 'gj01-2026-1111',
                'phone': '9876500001',
                'password': 'DriverStrongPass123!',
                'confirm_password': 'DriverStrongPass123!',
            },
        )
        self.assertContains(dup_license_res, 'A driver with this license number is already registered.')

        bad_phone_res = self.client.post(
            self.register_url,
            {
                'name': 'Another Driver',
                'email': 'fresh2@example.com',
                'license_number': 'GJ01-2026-3333',
                'phone': '12345',
                'password': 'DriverStrongPass123!',
                'confirm_password': 'DriverStrongPass123!',
            },
        )
        self.assertContains(bad_phone_res, 'Please enter a valid 10 to 15 digit phone number.')

        mismatch_res = self.client.post(
            self.register_url,
            {
                'name': 'Another Driver',
                'email': 'fresh3@example.com',
                'license_number': 'GJ01-2026-4444',
                'phone': '9876500002',
                'password': 'DriverStrongPass123!',
                'confirm_password': 'DifferentPassword123!',
            },
        )
        self.assertContains(mismatch_res, 'Passwords do not match.')

    def test_driver_login_dashboard_protection_and_logout(self):
        driver = Driver.objects.create(
            name='Jayesh Rana',
            email='jayesh@example.com',
            license_number='GJ05-2026-5555',
            mobile='9898123456',
            password='JayeshStrongPass123!',
        )

        # Unauthenticated dashboard access redirects to driver login
        unauth_res = self.client.get(self.dashboard_url)
        self.assertRedirects(unauth_res, self.login_url)

        # Wrong password shows generic error and creates no session
        bad_login = self.client.post(
            self.login_url,
            {'email': 'jayesh@example.com', 'password': 'WrongPassword!'},
        )
        self.assertEqual(bad_login.status_code, 200)
        self.assertContains(bad_login, 'Invalid email or password.')
        self.assertIsNone(self.client.session.get('driver_id'))

        # Valid login sets session and redirects to driver dashboard
        good_login = self.client.post(
            self.login_url,
            {'email': 'JAYESH@example.com', 'password': 'JayeshStrongPass123!'},
            follow=True,
        )
        self.assertRedirects(good_login, self.dashboard_url)
        self.assertTemplateUsed(good_login, 'core/driver_dashboard.html')
        self.assertContains(good_login, 'Welcome back, Jayesh Rana!')
        self.assertContains(good_login, 'GJ05-2026-5555')
        self.assertEqual(self.client.session.get('driver_id'), driver.pk)

        # Already logged-in driver visiting login page redirects to dashboard
        already_res = self.client.get(self.login_url)
        self.assertRedirects(already_res, self.dashboard_url)

        # Logout clears driver_id session and redirects to login
        logout_res = self.client.post(self.logout_url, follow=True)
        self.assertRedirects(logout_res, self.login_url)
        self.assertIsNone(self.client.session.get('driver_id'))
        self.assertContains(logout_res, 'You have been signed out successfully.')


class DriverDashboardLogoutAndForgotPasswordTests(TestCase):
    """Tests for Driver Dashboard details, POST-only Logout, and Driver Forgot Password."""

    def setUp(self):
        self.login_url = reverse('core:driver_login')
        self.dashboard_url = reverse('core:driver_dashboard')
        self.logout_url = reverse('core:driver_logout')
        self.forgot_url = reverse('core:driver_forgot_password')
        self.verify_url = reverse('core:driver_verify_otp')

        self.driver = Driver.objects.create(
            name='Suresh Parmar',
            email='suresh@example.com',
            license_number='GJ03-2026-7788',
            mobile='9876512345',
            password='SureshStrongPass123!',
        )

    def test_dashboard_shows_profile_placeholders_and_initials_for_logged_in_driver(self):
        session = self.client.session
        session['driver_id'] = self.driver.pk
        session.save()

        res = self.client.get(self.dashboard_url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Taxi Booking System - Driver')
        self.assertContains(res, 'Welcome back, Suresh Parmar!')
        self.assertContains(res, 'suresh@example.com')
        self.assertContains(res, 'GJ03-2026-7788')
        self.assertContains(res, '9876512345')
        self.assertContains(res, 'SP')
        self.assertContains(res, 'Assigned Rides: 0')
        self.assertContains(res, 'Completed Rides: 0')
        self.assertContains(res, 'Status: Offline')

    def test_dashboard_without_session_redirects_to_driver_login(self):
        res = self.client.get(self.dashboard_url)
        self.assertRedirects(res, self.login_url)

    def test_dashboard_with_deleted_driver_session_clears_session_and_redirects(self):
        session = self.client.session
        session['driver_id'] = 999999
        session.save()

        res = self.client.get(self.dashboard_url, follow=True)
        self.assertRedirects(res, self.login_url)
        self.assertIsNone(self.client.session.get('driver_id'))
        self.assertContains(res, 'Please sign in to access your driver dashboard.')

    def test_logout_post_clears_only_driver_id_and_blocks_dashboard(self):
        session = self.client.session
        session['driver_id'] = self.driver.pk
        session['passenger_user_id'] = 42
        session.save()

        res = self.client.post(self.logout_url, follow=True)
        self.assertRedirects(res, self.login_url)
        self.assertContains(res, 'You have been signed out successfully.')
        self.assertIsNone(self.client.session.get('driver_id'))
        self.assertEqual(self.client.session.get('passenger_user_id'), 42)

        after_res = self.client.get(self.dashboard_url)
        self.assertRedirects(after_res, self.login_url)

    def test_logout_get_returns_405_and_keeps_session(self):
        session = self.client.session
        session['driver_id'] = self.driver.pk
        session.save()

        res = self.client.get(self.logout_url)
        self.assertEqual(res.status_code, 405)
        self.assertEqual(self.client.session.get('driver_id'), self.driver.pk)

    def test_driver_forgot_password_page_loads_200(self):
        res = self.client.get(self.forgot_url)
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'core/driver_forgot_password.html')
        self.assertContains(res, 'Step 1 of 3')
        self.assertContains(res, 'name="email"')

    def test_driver_forgot_password_unknown_email_shows_error(self):
        res = self.client.post(self.forgot_url, {'email': 'missingdriver@example.com'})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'No registered driver account was found with this email.')
        self.assertEqual(len(mail.outbox), 0)

    def test_driver_forgot_password_valid_email_stores_otp_sends_mail_and_redirects(self):
        res = self.client.post(
            self.forgot_url,
            {'email': 'SURESH@example.com'},
        )
        self.assertRedirects(res, self.verify_url, fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)

        otp = self.client.session.get('driver_reset_otp')
        self.assertIsNotNone(otp)
        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())
        self.assertEqual(self.client.session.get('driver_reset_email'), 'suresh@example.com')
        self.assertEqual(self.client.session.get('driver_reset_id'), self.driver.pk)
        self.assertIsNotNone(self.client.session.get('driver_reset_otp_created_at'))
        self.assertFalse(self.client.session.get('driver_reset_verified'))
        self.assertIn(otp, mail.outbox[0].body)

    def test_full_driver_otp_verification_and_password_reset_flow(self):
        self.client.post(self.forgot_url, {'email': 'suresh@example.com'})
        otp = self.client.session.get('driver_reset_otp')
        self.assertIsNotNone(otp)

        # Wrong OTP rejected
        bad_otp_res = self.client.post(
            self.verify_url,
            {'otp': '000000' if otp != '000000' else '111111'},
        )
        self.assertEqual(bad_otp_res.status_code, 200)
        self.assertContains(bad_otp_res, 'Invalid OTP')

        # Valid OTP redirects to new password form
        reset_url = reverse('core:driver_reset_password')
        good_otp_res = self.client.post(self.verify_url, {'otp': otp}, follow=True)
        self.assertRedirects(good_otp_res, reset_url)
        self.assertTemplateUsed(good_otp_res, 'core/driver_reset_password.html')

        # Password mismatch rejected
        mismatch_res = self.client.post(
            reset_url,
            {'new_password': 'NewDriverPass456!', 'confirm_password': 'OtherDriverPass456!'},
        )
        self.assertEqual(mismatch_res.status_code, 200)
        self.assertContains(mismatch_res, 'Passwords do not match.')

        # Valid password reset saves hashed password, marks OTP used, clears session, redirects to login
        reset_res = self.client.post(
            reset_url,
            {'new_password': 'NewDriverPass456!', 'confirm_password': 'NewDriverPass456!'},
            follow=True,
        )
        self.assertRedirects(reset_res, self.login_url)
        self.assertContains(reset_res, 'Password reset successful.')
        self.assertIsNone(self.client.session.get('driver_reset_otp'))

        otp_obj = PasswordResetOTP.objects.filter(
            email='suresh@example.com', user_type='driver'
        ).first()
        self.assertTrue(otp_obj.is_used)

        # Login with new password succeeds
        login_res = self.client.post(
            self.login_url,
            {'email': 'suresh@example.com', 'password': 'NewDriverPass456!'},
            follow=True,
        )
        self.assertRedirects(login_res, self.dashboard_url)

    def test_driver_reset_password_without_verified_otp_and_expired_otp_rejected(self):
        reset_url = reverse('core:driver_reset_password')
        unverified_res = self.client.get(reset_url)
        self.assertRedirects(unverified_res, self.forgot_url)

        import time
        self.client.post(self.forgot_url, {'email': 'suresh@example.com'})
        session = self.client.session
        session['driver_reset_otp_created_at'] = time.time() - 700
        session.save()

        expired_res = self.client.get(self.verify_url, follow=True)
        self.assertRedirects(expired_res, self.forgot_url)
        self.assertContains(expired_res, 'Your OTP has expired.')

    def test_driver_otp_lockout_after_max_attempts_blocks_even_correct_otp(self):
        self.client.post(self.forgot_url, {'email': 'suresh@example.com'})
        otp = self.client.session.get('driver_reset_otp')
        self.assertIsNotNone(otp)
        wrong_otp = '000000' if otp != '000000' else '111111'

        for attempt in range(5):
            res = self.client.post(self.verify_url, {'otp': wrong_otp})
            self.assertEqual(res.status_code, 200)
            if attempt == 4:
                self.assertContains(res, 'Too many attempts.')

        otp_obj = PasswordResetOTP.objects.filter(
            email='suresh@example.com', user_type='driver'
        ).order_by('-created_at').first()
        self.assertTrue(otp_obj.is_used)
        self.assertEqual(otp_obj.attempts, 5)

        # Even submitting the previously valid OTP must now remain blocked
        locked_res = self.client.post(self.verify_url, {'otp': otp})
        self.assertEqual(locked_res.status_code, 200)
        self.assertContains(locked_res, 'OTP already used.')

    def test_driver_reset_password_rejects_weak_password_and_resend_works(self):
        import re

        self.client.post(self.forgot_url, {'email': 'suresh@example.com'})
        old_otp = self.client.session.get('driver_reset_otp')
        old_otp_obj = PasswordResetOTP.objects.filter(
            email='suresh@example.com', user_type='driver'
        ).order_by('-created_at').first()

        # Resend a fresh OTP for driver
        resend_res = self.client.post(
            reverse('core:otp_resend', args=['driver']),
            {'next': self.verify_url},
            follow=True,
        )
        self.assertRedirects(resend_res, self.verify_url)
        self.assertEqual(len(mail.outbox), 2)

        old_otp_obj.refresh_from_db()
        self.assertTrue(old_otp_obj.is_used)

        match = re.search(r'\b(\d{6})\b', mail.outbox[1].body)
        self.assertIsNotNone(match)
        new_otp = match.group(1)

        # Old OTP must be rejected on verify
        if old_otp != new_otp:
            stale_res = self.client.post(self.verify_url, {'otp': old_otp})
            self.assertEqual(stale_res.status_code, 200)

        # Verify fresh OTP
        reset_url = reverse('core:driver_reset_password')
        verify_res = self.client.post(self.verify_url, {'otp': new_otp}, follow=True)
        self.assertRedirects(verify_res, reset_url)

        # Weak password must be rejected
        weak_res = self.client.post(
            reset_url,
            {'new_password': '12345678', 'confirm_password': '12345678'},
        )
        self.assertEqual(weak_res.status_code, 200)

        # Valid strong password succeeds and clears driver reset session
        valid_res = self.client.post(
            reset_url,
            {'new_password': 'ResentDriverPass789!', 'confirm_password': 'ResentDriverPass789!'},
            follow=True,
        )
        self.assertRedirects(valid_res, self.login_url)
        self.assertIsNone(self.client.session.get('driver_reset_otp'))

        login_res = self.client.post(
            self.login_url,
            {'email': 'suresh@example.com', 'password': 'ResentDriverPass789!'},
            follow=True,
        )
        self.assertRedirects(login_res, self.dashboard_url)
