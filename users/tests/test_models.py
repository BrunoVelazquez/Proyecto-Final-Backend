from django.test import TestCase
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from users.models import User

class UserTest(TestCase):

    def setUp(self):
        self.user_data = {
            "nombre": "Test User",
            "mail": "test@test.com",
            "password": "secure_password123"
        }

    def test_create_user(self):
        """Test basic user creation and field assignment"""
        user = User.objects.create(**self.user_data)
        self.assertEqual(user.nombre, "Test User")
        self.assertEqual(user.mail, "test@test.com")
        self.assertEqual(user.password, "secure_password123")

    def test_string_representation(self):
        """Test the __str__ method of the user model"""
        user = User(**self.user_data)
        expected_str = f"Test User <test@test.com>"
        self.assertEqual(str(user), expected_str)

    def test_is_authenticated_property(self):
        """Test that is_authenticated is always True"""
        user = User(**self.user_data)
        self.assertTrue(user.is_authenticated)

    def test_set_password(self):
        """Test that set_password properly hashes the password"""
        user = User(nombre="Test", mail="test2@test.com")
        raw_password = "my_new_password"
        user.set_password(raw_password)
        
        # The password should not be the raw password
        self.assertNotEqual(user.password, raw_password)
        # It should be a hashed string
        self.assertNotEqual(user.password, "")

    def test_check_password(self):
        """Test check_password can verify the hashed password"""
        user = User(nombre="Test", mail="test3@test.com")
        raw_password = "my_new_password"
        user.set_password(raw_password)
        
        self.assertTrue(user.check_password(raw_password))
        self.assertFalse(user.check_password("wrong_password"))

    def test_email_must_be_unique(self):
        """Test the unique constraint on the email field"""
        User.objects.create(**self.user_data)
        
        with self.assertRaises(IntegrityError):
            User.objects.create(
                nombre="Another User", 
                mail="test@test.com", # Same email
                password="password"
            )

    def test_name_field_cannot_be_null(self):
        """Test that the database rejects null values for required fields"""
        user = User(nombre=None, mail="valid@test.com", password="password")
        with self.assertRaises(IntegrityError):
            user.save()

    def test_mail_field_cannot_be_null(self):
        """Test that the database rejects null values for required fields"""
        user = User(nombre="Test", mail=None, password="password")
        with self.assertRaises(IntegrityError):
            user.save()

    def test_password_field_cannot_be_null(self):
        """Test that the database rejects null values for required fields"""
        user = User(nombre="Test", mail="test@test.com", password=None)
        with self.assertRaises(IntegrityError):
            user.save()

    def test_name_field_cannot_be_blank(self):
        """Test that Django validation rejects empty strings"""
        user = User(nombre="", mail="valid2@test.com", password="password")
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_mail_field_cannot_be_blank(self):
        """Test that Django validation rejects empty strings"""
        user = User(nombre="Test", mail="", password="password")
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_password_field_cannot_be_blank(self):
        """Test that Django validation rejects empty strings"""
        user = User(nombre="Test", mail="test@test.com", password="")
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_email_field_must_be_valid(self):
        """Test that the email field validates email addresses"""
        user = User(nombre="Test", mail="invalid-email", password="password")
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_user_can_be_created_with_valid_data(self):
        """Test that a user can be created with valid data"""
        user = User.objects.create(**self.user_data)
        user.set_password(user.password)
        self.assertEqual(user.nombre, "Test User")
        self.assertEqual(user.mail, "test@test.com")
        self.assertTrue(user.check_password("secure_password123"))