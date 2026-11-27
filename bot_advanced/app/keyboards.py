"""InlineKeyboard builders for menus, dashboard, broadcast wizard, and admin."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from app.security import Role, ROLE_PERMISSIONS


def main_menu_keyboard(role: Role) -> InlineKeyboardMarkup:
    perms = ROLE_PERMISSIONS[role]
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("Profil Saya", callback_data="menu:profile")]
    ]
    if "dashboard.view" in perms:
        rows.append(
            [InlineKeyboardButton("Dashboard Monitoring", callback_data="dash:refresh")]
        )
    if "broadcast.send" in perms:
        rows.append(
            [
                InlineKeyboardButton("Buat Broadcast", callback_data="bc:start"),
                InlineKeyboardButton("Daftar Job", callback_data="jobs:list"),
            ]
        )
    if "admin.manage" in perms:
        rows.append(
            [InlineKeyboardButton("Kelola Multi-Admin", callback_data="admin:list")]
        )
    if "backup.create" in perms:
        rows.append(
            [InlineKeyboardButton("Backup Database", callback_data="dash:backup")]
        )
    return InlineKeyboardMarkup(rows)


def dashboard_keyboard(can_backup: bool) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("Refresh", callback_data="dash:refresh"),
            InlineKeyboardButton("Antrean", callback_data="dash:queue"),
        ],
        [
            InlineKeyboardButton("Statistik Broadcast", callback_data="dash:bstats"),
            InlineKeyboardButton("Daftar Job", callback_data="jobs:list"),
        ],
    ]
    if can_backup:
        rows.append(
            [InlineKeyboardButton("Jalankan Backup Sekarang", callback_data="dash:backup")]
        )
    return InlineKeyboardMarkup(rows)


def broadcast_audience_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Semua Pengguna Aktif", callback_data="bc_aud:all"),
                InlineKeyboardButton("Khusus Admin/Staf", callback_data="bc_aud:admins"),
            ],
            [InlineKeyboardButton("Batal", callback_data="bc_cancel")],
        ]
    )


def broadcast_timing_keyboard(can_schedule: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("Kirim Sekarang (Antrean)", callback_data="bc_time:now")]
    ]
    if can_schedule:
        rows.append(
            [InlineKeyboardButton("Jadwalkan Pengiriman", callback_data="bc_time:schedule")]
        )
    rows.append([InlineKeyboardButton("Batal", callback_data="bc_cancel")])
    return InlineKeyboardMarkup(rows)


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Konfirmasi & Proses", callback_data="bc_confirm:go"),
                InlineKeyboardButton("Batal", callback_data="bc_cancel"),
            ]
        ]
    )


def jobs_keyboard(scheduled_job_ids: list[int]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                f"Batalkan Job #{job_id}", callback_data=f"jobs:cancel:{job_id}"
            )
        ]
        for job_id in scheduled_job_ids[:5]
    ]
    rows.append([InlineKeyboardButton("Refresh Job", callback_data="jobs:list")])
    return InlineKeyboardMarkup(rows)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
