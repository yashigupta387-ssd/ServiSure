"""Registration and login (report test cases TC-01 to TC-05)."""
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role, User

from .factories import PASSWORD, make_area, make_customer, make_user


def registration_data(**overrides):
    data = {
        "first_name": "Riya",
        "last_name": "Sharma",
        "email": "riya@example.com",
        "phone": "9876543210",
        "locality": "",
        "role": Role.CUSTOMER,
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    def test_register_new_customer(self):
        """TC-01: Registering a new customer creates the account with the Customer role and opens the customer dashboard."""
        area = make_area("Alpha 1", zone="Alpha")
        response = self.client.post(reverse("accounts:register"), registration_data(locality=area.pk))
        self.assertRedirects(response, reverse("dashboard:customer"), fetch_redirect_response=False)
        user = User.objects.get(email="riya@example.com")
        self.assertTrue(user.has_role(Role.CUSTOMER))
        self.assertFalse(user.has_role(Role.WORKER))
        self.assertEqual(user.locality, area)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_register_existing_email(self):
        """TC-02: Registering with an email that already exists shows "already registered" and creates no account."""
        make_customer(email="riya@example.com")
        response = self.client.post(reverse("accounts:register"), registration_data(email="Riya@Example.com"))
        self.assertEqual(response.status_code, 200)
        errors = " ".join(response.context["form"].errors.get("email", []))
        self.assertIn("already registered", errors)
        self.assertEqual(User.objects.filter(email__iexact="riya@example.com").count(), 1)

    def test_register_weak_password(self):
        """TC-03: A weak password such as "12345" is rejected and no account is created."""
        response = self.client.post(reverse("accounts:register"),
                                    registration_data(password1="12345", password2="12345"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(email="riya@example.com").exists())


class LoginTests(TestCase):
    def test_login_redirects_by_role(self):
        """TC-04: Logging in with correct credentials redirects to home, which sends each role to its own dashboard."""
        make_customer(email="cust@example.com")
        response = self.client.post(reverse("accounts:login"), {"username": "CUST@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)
        response = self.client.get(reverse("accounts:home"))
        self.assertRedirects(response, reverse("dashboard:customer"), fetch_redirect_response=False)

        self.client.logout()
        make_user(email="work@example.com", roles=(Role.WORKER,))
        response = self.client.post(reverse("accounts:login"), {"username": "work@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)
        response = self.client.get(reverse("accounts:home"))
        self.assertRedirects(response, reverse("dashboard:worker"), fetch_redirect_response=False)

    def test_login_wrong_password(self):
        """TC-05: A wrong password shows an error and the user is not logged in."""
        make_customer(email="cust@example.com")
        response = self.client.post(reverse("accounts:login"), {"username": "cust@example.com", "password": "Wrong-Pass-99"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("incorrect", " ".join(response.context["form"].non_field_errors()))
        self.assertNotIn("_auth_user_id", self.client.session)
