"""
Plain-Python helpers for validating and serializing user data.
No DRF dependency — compatible with the project's vanilla Django views.
"""

import re


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def validate_register_payload(data: dict) -> list[str]:
    """
    Validate the registration payload.

    Returns a list of error strings (empty list means valid).

    Expected keys: name, email, password
    """
    errors = []

    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip()
    password = data.get('password', '')

    if not name:
        errors.append('name is required.')
    elif len(name) > 150:
        errors.append('name must be 150 characters or fewer.')

    if not email:
        errors.append('email is required.')
    elif not _EMAIL_RE.match(email):
        errors.append('email is not a valid email address.')

    if not password:
        errors.append('password is required.')
    elif len(password) < 8:
        errors.append('password must be at least 8 characters.')

    return errors


def validate_login_payload(data: dict) -> list[str]:
    """
    Validate the login payload.

    Returns a list of error strings (empty list means valid).

    Expected keys: email, password
    """
    errors = []

    if not (data.get('email') or '').strip():
        errors.append('email is required.')
    if not data.get('password'):
        errors.append('password is required.')

    return errors


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def user_to_dict(user) -> dict:
    """
    Serialize a User model instance to a safe dictionary.
    The password field is intentionally excluded.
    """
    return {
        'id':         user.pk,
        'name':       user.name,
        'email':      user.email,
        'is_active':  user.is_active,
        'created_at': user.created_at.isoformat() if user.created_at else None,
    }
