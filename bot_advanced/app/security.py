"""Role-based access control (RBAC) for multi-admin permissions."""

from enum import Enum
from functools import wraps
from typing import Awaitable, Callable

from telegram import Update
from telegram.ext import ContextTypes


class Role(str, Enum):
    SUPERADMIN = "superadmin"
    ADMIN = "admin"
    OPERATOR = "operator"
    MODERATOR = "moderator"
    USER = "user"


ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.SUPERADMIN: frozenset(
        {
            "admin.manage",
            "broadcast.send",
            "broadcast.schedule",
            "dashboard.view",
            "backup.create",
            "users.view",
        }
    ),
    Role.ADMIN: frozenset(
        {
            "broadcast.send",
            "broadcast.schedule",
            "dashboard.view",
            "backup.create",
            "users.view",
        }
    ),
    Role.OPERATOR: frozenset(
        {
            "broadcast.send",
            "dashboard.view",
            "users.view",
        }
    ),
    Role.MODERATOR: frozenset(
        {
            "dashboard.view",
            "users.view",
        }
    ),
    Role.USER: frozenset(),
}

ASSIGNABLE_ROLES: tuple[str, ...] = (
    Role.SUPERADMIN.value,
    Role.ADMIN.value,
    Role.OPERATOR.value,
    Role.MODERATOR.value,
    Role.USER.value,
)


def parse_role(value: str) -> Role:
    try:
        return Role(value.strip().lower())
    except ValueError as exc:
        valid = ", ".join(ASSIGNABLE_ROLES)
        raise ValueError(f"Role tidak valid '{value}'. Pilihan: {valid}") from exc


def get_effective_role(user_id: int, settings, repo) -> Role:
    """Resolve user's role, treating SUPERADMIN_IDS in .env as authoritative."""
    if user_id in settings.superadmin_ids:
        return Role.SUPERADMIN
    record = repo.get_user(user_id)
    if record is None:
        return Role.USER
    try:
        return Role(record.role)
    except ValueError:
        return Role.USER


def has_permission(user_id: int, permission: str, settings, repo) -> bool:
    role = get_effective_role(user_id, settings, repo)
    return permission in ROLE_PERMISSIONS[role]


def require_permission(
    permission: str,
) -> Callable[
    [Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[object]]],
    Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[object]],
]:
    """Decorator for CommandHandler and CallbackQueryHandler permission checks."""

    def decorator(func):
        @wraps(func)
        async def wrapper(
            update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs
        ):
            user = update.effective_user
            if user is None:
                return None

            settings = context.application.bot_data["settings"]
            repo = context.application.bot_data["repo"]

            if not has_permission(user.id, permission, settings, repo):
                repo.record_audit(
                    user_id=user.id,
                    event="permission_denied",
                    detail=f"permission={permission}",
                )
                msg = (
                    f"Akses ditolak. Membutuhkan izin '{permission}' "
                    f"(role Anda: {get_effective_role(user.id, settings, repo).value})."
                )
                if update.callback_query:
                    await update.callback_query.answer(msg, show_alert=True)
                elif update.effective_message:
                    await update.effective_message.reply_text(msg)
                return None

            return await func(update, context, *args, **kwargs)

        return wrapper

    return decorator


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
