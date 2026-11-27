"""Multi-admin management handlers: /admins, /setrole."""

import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.security import ASSIGNABLE_ROLES, Role, parse_role, require_permission

logger = logging.getLogger("bot_advanced.handlers.admin")


def build_staff_summary(settings, repo) -> str:
    staff = repo.list_staff()
    lines = ["Daftar Multi-Admin & Staf:"]
    seen_ids: set[int] = set()
    for sid in sorted(settings.superadmin_ids):
        seen_ids.add(sid)
        lines.append(f"- {sid} | role: superadmin (.env)")
    for member in staff:
        if member.user_id in seen_ids:
            continue
        uname = f"@{member.username}" if member.username else member.first_name
        lines.append(f"- {member.user_id} ({uname}) | role: {member.role}")

    if len(lines) == 1:
        lines.append("- Belum ada admin terdaftar.")
    lines.append(
        "\nRole tersedia: " + ", ".join(ASSIGNABLE_ROLES) + "\nGunakan: /setrole <user_id> <role>"
    )
    return "\n".join(lines)


@require_permission("users.view")
async def admins_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    await update.effective_message.reply_text(build_staff_summary(settings, repo))


@require_permission("admin.manage")
async def setrole_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Assign a role to a registered user (superadmin only)."""
    if not update.effective_message or not update.effective_user:
        return

    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]

    if not context.args or len(context.args) != 2:
        await update.effective_message.reply_text(
            "Format: /setrole <user_id> <role>\n"
            f"Pilihan role: {', '.join(ASSIGNABLE_ROLES)}"
        )
        return

    raw_id, raw_role = context.args
    if not raw_id.lstrip("-").isdigit():
        await update.effective_message.reply_text("user_id harus berupa angka.")
        return

    target_id = int(raw_id)
    if target_id in settings.superadmin_ids:
        await update.effective_message.reply_text(
            "User ID ini terdaftar sebagai SUPERADMIN_IDS di .env dan tidak dapat diubah lewat chat."
        )
        return

    try:
        new_role = parse_role(raw_role)
    except ValueError as exc:
        await update.effective_message.reply_text(str(exc))
        return

    target = repo.get_user(target_id)
    if target is None:
        await update.effective_message.reply_text(
            f"User {target_id} belum terdaftar. Minta user menjalankan /start terlebih dahulu."
        )
        return

    repo.set_user_role(target_id, new_role.value)
    repo.record_audit(
        update.effective_user.id,
        "role_changed",
        f"target={target_id}, new_role={new_role.value}",
    )
    logger.info(
        "Superadmin %s mengubah role user %s menjadi %s",
        update.effective_user.id,
        target_id,
        new_role.value,
    )
    await update.effective_message.reply_text(
        f"Role user {target_id} ({target.first_name}) berhasil diubah menjadi '{new_role.value}'."
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
