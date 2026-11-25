import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.authentication import (
    PasswordHasher,
    PasswordPolicy,
)
from app.domain.exceptions import ValidationError


@pytest.fixture
def password():
    return "DonJuancho2026!"


@pytest.fixture
def hasher():
    return PasswordHasher(
        PasswordHash(
            (
                Argon2Hasher(
                    time_cost=1,
                    memory_cost=8192,
                    parallelism=1,
                ),
            )
        )
    )


def test_password_policy_valid(password):
    PasswordPolicy.validate(password)


def test_password_policy_minimum_length():
    PasswordPolicy.validate("a" * 12)


def test_password_policy_maximum_length():
    PasswordPolicy.validate("a" * 128)


def test_password_policy_short_password():
    with pytest.raises(ValidationError):
        PasswordPolicy.validate("123456")


def test_password_policy_long_password():
    with pytest.raises(ValidationError):
        PasswordPolicy.validate("a" * 129)


def test_password_policy_empty_password():
    with pytest.raises(ValidationError):
        PasswordPolicy.validate("")


def test_password_policy_whitespace():
    with pytest.raises(ValidationError):
        PasswordPolicy.validate(" " * 12)


def test_password_policy_invalid_type():
    with pytest.raises(ValidationError):
        PasswordPolicy.validate(123456789012)


def test_password_hash_creation(hasher, password):
    hashed = hasher.hash_password(password)

    assert hashed.startswith("$argon2id$")


def test_password_hash_not_plaintext(hasher, password):
    hashed = hasher.hash_password(password)

    assert hashed != password
    assert password not in hashed


def test_password_random_salt(hasher, password):
    first = hasher.hash_password(password)
    second = hasher.hash_password(password)

    assert first != second


def test_password_correct_verification(hasher, password):
    hashed = hasher.hash_password(password)

    assert hasher.verify_password(password, hashed)


def test_password_incorrect_verification(hasher, password):
    hashed = hasher.hash_password(password)

    assert not hasher.verify_password("WrongPassword123", hashed)


def test_password_empty_verification(hasher, password):
    hashed = hasher.hash_password(password)

    assert not hasher.verify_password("", hashed)


def test_password_invalid_hash(hasher, password):
    assert not hasher.verify_password(password, "invalid-hash")


def test_password_empty_hash(hasher, password):
    assert not hasher.verify_password(password, "")


def test_password_invalid_input_type(hasher, password):
    hashed = hasher.hash_password(password)

    assert not hasher.verify_password(None, hashed)


def test_password_oversized_verification(hasher, password):
    hashed = hasher.hash_password(password)

    assert not hasher.verify_password("a" * 129, hashed)


def test_password_hash_rejects_short_password(hasher):
    with pytest.raises(ValidationError):
        hasher.hash_password("1234")


def test_password_verify_without_update(hasher, password):
    hashed = hasher.hash_password(password)

    valid, updated = hasher.verify_and_update(
        password,
        hashed,
    )

    assert valid
    assert updated is None


def test_password_verify_and_update(hasher, password):
    old_hasher = PasswordHasher(
        PasswordHash(
            (
                Argon2Hasher(
                    time_cost=1,
                    memory_cost=4096,
                    parallelism=1,
                ),
            )
        )
    )

    old_hash = old_hasher.hash_password(password)

    valid, updated = hasher.verify_and_update(
        password,
        old_hash,
    )

    assert valid
    assert updated is not None
    assert updated != old_hash
    assert hasher.verify_password(password, updated)


def test_password_update_wrong_password(hasher, password):
    hashed = hasher.hash_password(password)

    valid, updated = hasher.verify_and_update(
        "WrongPassword123",
        hashed,
    )

    assert not valid
    assert updated is None


def test_password_update_invalid_hash(hasher, password):
    valid, updated = hasher.verify_and_update(
        password,
        "invalid-hash",
    )

    assert not valid
    assert updated is None


def test_password_unicode(hasher):
    password = "ContraseñaSegura2026!"

    hashed = hasher.hash_password(password)

    assert hasher.verify_password(password, hashed)


def test_password_preserves_spaces(hasher):
    password = " Mi contrasena segura "

    hashed = hasher.hash_password(password)

    assert hasher.verify_password(password, hashed)
    assert not hasher.verify_password(password.strip(), hashed)


def test_password_production_configuration(password):
    hasher = PasswordHasher()

    hashed = hasher.hash_password(password)

    assert hashed.startswith("$argon2id$")
    assert "m=65536,t=3,p=4" in hashed
    assert hasher.verify_password(password, hashed)
