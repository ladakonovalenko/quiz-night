"""Hosts: the people who run quizzes. A host is Django's user model (AUTH_USER_MODEL),
so the same account logs into the REST API (JWT) and into Django Admin."""

from typing import Any, ClassVar

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from common.security import hash_password, verify_password


class HostManager(BaseUserManager["Host"]):
    def create_user(self, email: str, password: str | None = None, **fields: Any) -> "Host":
        host = self.model(email=email.strip().lower(), **fields)
        host.set_password(password)
        host.save(using=self._db)
        return host

    def create_superuser(self, email: str, password: str | None = None, **fields: Any) -> "Host":
        fields.setdefault("display_name", "Admin")
        return self.create_user(email, password, is_superuser=True, **fields)


class Host(AbstractBaseUser):
    # Stored lower-cased by the services, so the unique index is case-insensitive in practice.
    email = models.EmailField(max_length=254, unique=True)
    # Django calls it `password`; the column keeps the old name (same schema as before).
    password = models.CharField(max_length=100, db_column="password_hash")
    display_name = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    # Every host may open the admin site; it shows only their own quizzes.
    is_staff = models.BooleanField(default=True)
    is_superuser = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["display_name"]

    objects = HostManager()

    class Meta:
        db_table = "hosts"
        verbose_name = "ведучий"
        verbose_name_plural = "ведучі"

    def __str__(self) -> str:
        return f"{self.display_name} <{self.email}>"

    # ---- passwords: plain bcrypt, like the FastAPI version (see D-25) ----
    def set_password(self, raw_password: str | None, rounds: int | None = None) -> None:
        if raw_password is None:
            self.set_unusable_password()
            return
        self.password = hash_password(raw_password, rounds or settings.APP.bcrypt_rounds)
        self._password = raw_password

    def check_password(self, raw_password: str | None) -> bool:
        return raw_password is not None and verify_password(raw_password, self.password)

    # ---- admin permissions: a superuser sees everything, a host only the quiz editor ----
    def has_perm(self, perm: str, obj: object = None) -> bool:
        if not self.is_active:
            return False
        return self.is_superuser or perm.startswith("quizzes.")

    def has_module_perms(self, app_label: str) -> bool:
        return self.is_active and (self.is_superuser or app_label == "quizzes")
