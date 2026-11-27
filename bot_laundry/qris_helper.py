"""Static QRIS image loader and fallback QR code card generator."""

import io
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

from config import Config


def get_qris_image_bytes(config: Config) -> tuple[bytes, bool]:
    """Return (png_or_image_bytes, is_demo_placeholder).

    Priority:
    1. Real static QRIS image file at config.qris_image_path if present.
    2. Rendered PNG card from config.qris_string (EMVCo static QRIS payload) if set.
    3. Generated clearly marked demo QRIS card so the bot works out of the box.
    """
    if config.qris_image_path.exists() and config.qris_image_path.is_file():
        return config.qris_image_path.read_bytes(), False

    if config.qris_string:
        return _render_qris_card(config.qris_string, config.qris_merchant_name, is_demo=False), False

    demo_payload = (
        f"DEMO-QRIS|{config.qris_merchant_name}|"
        "Ganti dengan QRIS_IMAGE_PATH atau QRIS_STRING asli di .env"
    )
    return _render_qris_card(demo_payload, config.qris_merchant_name, is_demo=True), True


def _render_qris_card(payload: str, merchant_name: str, is_demo: bool) -> bytes:
    """Render a clean, high-contrast QRIS payment card PNG in memory."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#111827", back_color="#FFFFFF").convert("RGB")

    qr_w, qr_h = qr_img.size
    header_h = 84
    footer_h = 72
    canvas_w = max(qr_w + 64, 420)
    canvas_h = header_h + qr_h + footer_h

    card = Image.new("RGB", (canvas_w, canvas_h), "#FFFFFF")
    draw = ImageDraw.Draw(card)
    font = ImageFont.load_default()

    # High-contrast header bar
    header_bg = "#B91C1C" if is_demo else "#0F52BA"
    draw.rectangle([(0, 0), (canvas_w, header_h)], fill=header_bg)
    title_line = "QRIS STATIC (MODE DEMO)" if is_demo else "QRIS STATIC PEMBAYARAN"
    draw.text((24, 18), title_line, fill="#FFFFFF", font=font)
    draw.text((24, 44), f"Merchant: {merchant_name[:42]}", fill="#FFFFFF", font=font)

    qr_x = (canvas_w - qr_w) // 2
    card.paste(qr_img, (qr_x, header_h + 8))

    footer_y = header_h + qr_h + 16
    note_1 = (
        "PERHATIAN: Ini QRIS demo. Isi QRIS_IMAGE_PATH / QRIS_STRING di .env."
        if is_demo
        else "Scan via QRIS (GoPay, OVO, DANA, ShopeePay, Mobile Banking)."
    )
    note_2 = "Masukkan nominal sesuai tagihan order, lalu kirim bukti ke Admin."
    draw.text((24, footer_y), note_1[:64], fill="#18181B", font=font)
    draw.text((24, footer_y + 22), note_2, fill="#475569", font=font)

    buf = io.BytesIO()
    card.save(buf, format="PNG")
    return buf.getvalue()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
