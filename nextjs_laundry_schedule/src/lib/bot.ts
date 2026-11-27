import { Bot, InlineKeyboard } from "grammy";
import { getConfig, type BotConfig } from "./config";
import {
  PACKAGES,
  SLOTS,
  createBooking,
  getCustomer,
  getDb,
  getSession,
  getSlotUsedKg,
  listUserBookings,
  setSession,
  updateBookingStatus,
  upsertCustomer,
} from "./db";

function idr(n: number): string {
  return `Rp ${n.toLocaleString("id-ID")}`;
}

function esc(s: string): string {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function addDaysIso(days: number): string {
  const d = new Date(Date.now() + days * 86400000);
  return d.toISOString().slice(0, 10);
}

export function createLaundryScheduleBot(overrideConfig?: BotConfig): Bot {
  const config = overrideConfig ?? getConfig();
  if (!config.botToken) {
    throw new Error("BOT_TOKEN belum dikonfigurasi pada environment.");
  }

  const bot = new Bot(config.botToken);
  const db = getDb(config.dbPath);

  bot.command("start", async (ctx) => {
    const uid = ctx.from?.id;
    const customer = uid ? getCustomer(db, uid) : null;
    const kb = new InlineKeyboard()
      .text("Daftar Member", "lks:reg")
      .text("Booking Jadwal", "lks:book")
      .row()
      .text("Cek Slot", "lks:slots")
      .text("Tiket Saya", "lks:mytickets");

    const statusLine = customer
      ? `Terdaftar: <b>${esc(customer.full_name)}</b>`
      : "Belum terdaftar (klik <b>Daftar Member</b>)";

    await ctx.reply(
      `<b>${esc(config.laundryName)} (Next.js Webhook)</b>\nStatus: ${statusLine}\n\n` +
        `<blockquote>Kapasitas per slot: <b>${config.slotCapacityKg} kg</b>\nGunakan /daftar, /jadwal, /booking, atau /tiket.</blockquote>`,
      { parse_mode: "HTML", reply_markup: kb }
    );
  });

  bot.command("help", async (ctx) => {
    await ctx.reply(
      "<b>Perintah Penjadwalan Laundry Kiloan:</b>\n" +
        "/daftar - Pendaftaran pelanggan kiloan\n" +
        "/jadwal - Cek sisa kuota slot pagi/siang/sore\n" +
        "/booking - Wizard penjadwalan cucian\n" +
        "/tiket - Riwayat tiket jadwal\n" +
        "/selesai KODE - Tandai booking selesai (Admin)",
      { parse_mode: "HTML" }
    );
  });

  bot.command("jadwal", async (ctx) => {
    const lines = ["<b>Ketersediaan Slot Cuci Kiloan</b>", ""];
    for (const [offset, label] of [
      [0, "Hari Ini"],
      [1, "Besok"],
    ] as const) {
      const d = addDaysIso(offset);
      lines.push(`<b>${label} (${d})</b>`);
      for (const s of SLOTS) {
        const sisa = Math.max(0, config.slotCapacityKg - getSlotUsedKg(db, d, s.code));
        lines.push(`  - ${s.label}: sisa <b>${sisa} kg</b> / ${config.slotCapacityKg} kg`);
      }
    }
    await ctx.reply(lines.join("\n"), {
      parse_mode: "HTML",
      reply_markup: new InlineKeyboard().text("Booking Slot Sekarang", "lks:book"),
    });
  });

  bot.command("daftar", async (ctx) => {
    if (!ctx.from) return;
    setSession(db, ctx.from.id, { step: "REG_NAME", data: {} });
    await ctx.reply("<b>Pendaftaran Member</b>\nKetik <b>Nama Lengkap</b> Anda:", {
      parse_mode: "HTML",
    });
  });

  bot.command("booking", async (ctx) => {
    if (!ctx.from) return;
    const customer = getCustomer(db, ctx.from.id);
    if (!customer) {
      await ctx.reply("Silakan daftar member terlebih dahulu lewat /daftar.", {
        reply_markup: new InlineKeyboard().text("Daftar Sekarang", "lks:reg"),
      });
      return;
    }
    const kb = new InlineKeyboard();
    for (const [code, pkg] of Object.entries(PACKAGES)) {
      kb.text(`${pkg.name} (${idr(pkg.pricePerKg)}/kg)`, `lks:pkg:${code}`).row();
    }
    setSession(db, ctx.from.id, { step: "BOOK_PKG", data: {} });
    await ctx.reply("<b>Booking Laundry Kiloan</b>\nPilih paket layanan:", {
      parse_mode: "HTML",
      reply_markup: kb,
    });
  });

  bot.command("tiket", async (ctx) => {
    if (!ctx.from) return;
    const list = listUserBookings(db, ctx.from.id);
    if (list.length === 0) {
      await ctx.reply("Belum ada jadwal cucian Anda.");
      return;
    }
    const lines = ["<b>Tiket Penjadwalan Anda</b>", ""];
    const kb = new InlineKeyboard();
    for (const b of list) {
      lines.push(
        `<code>${esc(b.booking_code)}</code> | ${b.schedule_date} (${b.slot_label}) | ${b.weight_kg} kg | <b>${esc(b.status)}</b>`
      );
      if (b.status === "Terjadwal") {
        kb.text(`Batalkan ${b.booking_code}`, `lks:cancel:${b.booking_code}`).row();
      }
    }
    await ctx.reply(lines.join("\n"), { parse_mode: "HTML", reply_markup: kb });
  });

  bot.command("selesai", async (ctx) => {
    if (!ctx.from || !config.adminIds.has(ctx.from.id)) {
      await ctx.reply("Akses ditolak. Khusus admin.");
      return;
    }
    const code = (ctx.match ?? "").trim();
    if (!code) {
      await ctx.reply("Format: /selesai KODE_BOOKING");
      return;
    }
    const updated = updateBookingStatus(db, code, "Selesai");
    if (!updated) {
      await ctx.reply("Kode booking tidak ditemukan.");
      return;
    }
    await ctx.reply(`Booking <code>${esc(updated.booking_code)}</code> selesai.`, {
      parse_mode: "HTML",
    });
  });

  bot.on("callback_query:data", async (ctx) => {
    const data = ctx.callbackQuery.data;
    const uid = ctx.from.id;

    if (data === "lks:reg") {
      await ctx.answerCallbackQuery();
      setSession(db, uid, { step: "REG_NAME", data: {} });
      await ctx.reply("<b>Pendaftaran Member</b>\nKetik <b>Nama Lengkap</b> Anda:", {
        parse_mode: "HTML",
      });
      return;
    }

    if (data === "lks:book") {
      await ctx.answerCallbackQuery();
      if (!getCustomer(db, uid)) {
        await ctx.reply("Daftar member dahulu via /daftar.");
        return;
      }
      const kb = new InlineKeyboard();
      for (const [code, pkg] of Object.entries(PACKAGES)) {
        kb.text(`${pkg.name} (${idr(pkg.pricePerKg)}/kg)`, `lks:pkg:${code}`).row();
      }
      setSession(db, uid, { step: "BOOK_PKG", data: {} });
      await ctx.reply("<b>Booking Laundry Kiloan</b>\nPilih paket layanan:", {
        parse_mode: "HTML",
        reply_markup: kb,
      });
      return;
    }

    if (data === "lks:slots") {
      await ctx.answerCallbackQuery();
      const d = addDaysIso(0);
      const lines = [`<b>Slot Hari Ini (${d})</b>`];
      for (const s of SLOTS) {
        const sisa = Math.max(0, config.slotCapacityKg - getSlotUsedKg(db, d, s.code));
        lines.push(`- ${s.label}: sisa <b>${sisa} kg</b>`);
      }
      await ctx.reply(lines.join("\n"), { parse_mode: "HTML" });
      return;
    }

    if (data === "lks:mytickets") {
      await ctx.answerCallbackQuery();
      const list = listUserBookings(db, uid);
      await ctx.reply(
        list.length
          ? list.map((b) => `<code>${b.booking_code}</code> - ${b.status} (${b.weight_kg} kg)`).join("\n")
          : "Belum ada tiket.",
        { parse_mode: "HTML" }
      );
      return;
    }

    if (data.startsWith("lks:pkg:")) {
      await ctx.answerCallbackQuery();
      const pkgCode = data.split(":")[2];
      setSession(db, uid, { step: "BOOK_DATE", data: { pkgCode } });
      const kb = new InlineKeyboard()
        .text(`Hari Ini (${addDaysIso(0)})`, `lks:date:${addDaysIso(0)}`)
        .text(`Besok (${addDaysIso(1)})`, `lks:date:${addDaysIso(1)}`);
      await ctx.editMessageText("Pilih tanggal penjemputan/cuci:", { reply_markup: kb });
      return;
    }

    if (data.startsWith("lks:date:")) {
      await ctx.answerCallbackQuery();
      const schedDate = data.split(":")[2];
      const sess = getSession(db, uid);
      if (!sess) return;
      setSession(db, uid, { step: "BOOK_SLOT", data: { ...sess.data, schedDate } });
      const kb = new InlineKeyboard();
      for (const s of SLOTS) {
        const sisa = Math.max(0, config.slotCapacityKg - getSlotUsedKg(db, schedDate, s.code));
        kb.text(`${s.label} (sisa ${sisa} kg)`, `lks:slot:${s.code}`).row();
      }
      await ctx.editMessageText(`Pilih slot waktu untuk <b>${schedDate}</b>:`, {
        parse_mode: "HTML",
        reply_markup: kb,
      });
      return;
    }

    if (data.startsWith("lks:slot:")) {
      await ctx.answerCallbackQuery();
      const slotCode = data.split(":")[2];
      const sess = getSession(db, uid);
      if (!sess) return;
      setSession(db, uid, { step: "BOOK_WEIGHT", data: { ...sess.data, slotCode } });
      await ctx.editMessageText("Ketik perkiraan berat cucian dalam <b>kg</b> (contoh: 4):", {
        parse_mode: "HTML",
      });
      return;
    }

    if (data.startsWith("lks:cancel:")) {
      const code = data.split(":")[2];
      const updated = updateBookingStatus(db, code, "Dibatalkan");
      await ctx.answerCallbackQuery({ text: updated ? "Dibatalkan" : "Tidak ditemukan" });
      if (updated) {
        await ctx.reply(`Tiket <code>${esc(updated.booking_code)}</code> dibatalkan.`, {
          parse_mode: "HTML",
        });
      }
    }
  });

  bot.on("message:text", async (ctx) => {
    const uid = ctx.from?.id;
    if (!uid) return;
    const text = ctx.message.text.trim();
    const sess = getSession(db, uid);
    if (!sess) {
      await ctx.reply("Ketik /start untuk membuka menu penjadwalan laundry kiloan.");
      return;
    }

    if (sess.step === "REG_NAME") {
      setSession(db, uid, { step: "REG_PHONE", data: { fullName: text } });
      await ctx.reply("Ketik <b>Nomor HP / WhatsApp</b> Anda:", { parse_mode: "HTML" });
    } else if (sess.step === "REG_PHONE") {
      setSession(db, uid, { step: "REG_ADDR", data: { ...sess.data, phone: text } });
      await ctx.reply("Ketik <b>Alamat Lengkap</b> Anda:", { parse_mode: "HTML" });
    } else if (sess.step === "REG_ADDR") {
      const c = upsertCustomer(
        db,
        uid,
        String(sess.data.fullName),
        String(sess.data.phone),
        text
      );
      setSession(db, uid, null);
      await ctx.reply(
        `Member terdaftar: <b>${esc(c.full_name)}</b> (${esc(c.phone)}). Klik tombol untuk booking:`,
        {
          parse_mode: "HTML",
          reply_markup: new InlineKeyboard().text("Booking Jadwal", "lks:book"),
        }
      );
    } else if (sess.step === "BOOK_WEIGHT") {
      const kg = Number(text.replace(",", "."));
      if (!Number.isFinite(kg) || kg <= 0 || kg > 100) {
        await ctx.reply("Masukkan berat kg yang valid (contoh: 3.5).");
        return;
      }
      const customer = getCustomer(db, uid);
      if (!customer) {
        setSession(db, uid, null);
        await ctx.reply("Data member tidak ditemukan. Jalankan /daftar.");
        return;
      }
      try {
        const b = createBooking(
          db,
          customer,
          String(sess.data.pkgCode),
          kg,
          String(sess.data.schedDate),
          String(sess.data.slotCode),
          config.slotCapacityKg
        );
        setSession(db, uid, null);
        await ctx.reply(
          `<b>Jadwal Laundry Tercatat!</b>\nKode: <code>${esc(b.booking_code)}</code>\n` +
            `Paket: ${esc(b.package_name)}\nBerat: ${b.weight_kg} kg (${idr(b.total_price)})\n` +
            `Waktu: ${b.schedule_date} | ${esc(b.slot_label)}`,
          { parse_mode: "HTML" }
        );
      } catch (err) {
        await ctx.reply(err instanceof Error ? err.message : "Gagal membuat booking.");
      }
    }
  });

  return bot;
}
