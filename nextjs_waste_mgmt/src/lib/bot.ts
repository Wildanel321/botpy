import { Bot, InlineKeyboard } from "grammy";
import { getConfig, type BotConfig } from "./config";
import {
  confirmDeposit,
  createDeposit,
  getDb,
  getEcoStats,
  getMember,
  getSession,
  listWasteTypes,
  setSession,
  upsertMember,
} from "./db";

function idr(n: number): string {
  return `Rp ${n.toLocaleString("id-ID")}`;
}
function esc(s: string): string {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

export function createWasteMgmtBot(overrideConfig?: BotConfig): Bot {
  const config = overrideConfig ?? getConfig();
  if (!config.botToken) throw new Error("BOT_TOKEN belum dikonfigurasi.");
  const bot = new Bot(config.botToken);
  const db = getDb(config.dbPath);

  bot.command("start", async (ctx) => {
    const s = getEcoStats(db);
    const kb = new InlineKeyboard()
      .text("Daftar Nasabah", "smp:reg")
      .text("Setor / Jemput", "smp:setor")
      .row()
      .text("Harga Sampah", "smp:prices")
      .text("Statistik", "smp:stats");
    await ctx.reply(
      `<b>${esc(config.facilityName)} (Next.js Webhook)</b>\n\n` +
        `<blockquote>Warga: <b>${s.memberCount}</b> | Terkelola: <b>${s.totalKg} kg</b> | Tabungan: <b>${idr(s.totalRp)}</b></blockquote>`,
      { parse_mode: "HTML", reply_markup: kb }
    );
  });

  bot.command("help", async (ctx) => {
    await ctx.reply(
      "<b>Perintah Pengelolaan Sampah:</b>\n" +
        "/daftar_warga - Daftar nasabah bank sampah\n" +
        "/harga_sampah - Tarif &amp; poin per kg\n" +
        "/setor - Ajukan setor/jemput sampah\n" +
        "/saldo - Cek saldo Rp &amp; poin\n" +
        "/konfirmasi_sampah KODE - Konfirmasi timbangan (Admin)",
      { parse_mode: "HTML" }
    );
  });

  bot.command("harga_sampah", async (ctx) => {
    const lines = listWasteTypes(db).map(
      (w) => `<code>${w.code}</code> <b>${esc(w.name)}</b>: ${idr(w.price_per_kg)}/kg (+${w.points_per_kg} poin)`
    );
    await ctx.reply(["<b>Harga Sampah Terpilah</b>", "", ...lines].join("\n"), { parse_mode: "HTML" });
  });

  bot.command("daftar_warga", async (ctx) => {
    if (!ctx.from) return;
    setSession(db, ctx.from.id, { step: "REG_NAME", data: {} });
    await ctx.reply("Ketik <b>Nama Lengkap</b> Anda:", { parse_mode: "HTML" });
  });

  bot.command("saldo", async (ctx) => {
    if (!ctx.from) return;
    const m = getMember(db, ctx.from.id);
    if (!m) {
      await ctx.reply("Belum terdaftar. Jalankan /daftar_warga.");
      return;
    }
    await ctx.reply(
      `<b>Tabungan Sampah</b>\nNama: ${esc(m.full_name)}\nSaldo: <b>${idr(m.balance_rp)}</b> | Poin: <b>${m.points}</b> | Total: <b>${m.total_kg} kg</b>`,
      { parse_mode: "HTML" }
    );
  });

  bot.command("setor", async (ctx) => {
    if (!ctx.from) return;
    if (!getMember(db, ctx.from.id)) {
      await ctx.reply("Silakan daftar dahulu via /daftar_warga.");
      return;
    }
    const kb = new InlineKeyboard();
    for (const w of listWasteTypes(db)) kb.text(`${w.name} (${idr(w.price_per_kg)}/kg)`, `smp:type:${w.code}`).row();
    setSession(db, ctx.from.id, { step: "DEP_TYPE", data: {} });
    await ctx.reply("<b>Setor Sampah</b>\nPilih jenis sampah:", { parse_mode: "HTML", reply_markup: kb });
  });

  bot.command("konfirmasi_sampah", async (ctx) => {
    if (!ctx.from || (config.adminIds.size > 0 && !config.adminIds.has(ctx.from.id))) {
      await ctx.reply("Akses ditolak.");
      return;
    }
    const done = confirmDeposit(db, ctx.match ?? "");
    await ctx.reply(
      done ? `Setoran ${done.deposit_code} selesai (${idr(done.value_rp)} dikreditkan).` : "Setoran tidak ditemukan / sudah selesai."
    );
  });

  bot.on("callback_query:data", async (ctx) => {
    const data = ctx.callbackQuery.data;
    const uid = ctx.from.id;
    await ctx.answerCallbackQuery();

    if (data === "smp:reg") {
      setSession(db, uid, { step: "REG_NAME", data: {} });
      await ctx.reply("Ketik <b>Nama Lengkap</b> Anda:", { parse_mode: "HTML" });
    } else if (data === "smp:setor") {
      if (!getMember(db, uid)) {
        await ctx.reply("Silakan daftar dahulu via /daftar_warga.");
        return;
      }
      const kb = new InlineKeyboard();
      for (const w of listWasteTypes(db)) kb.text(`${w.name} (${idr(w.price_per_kg)}/kg)`, `smp:type:${w.code}`).row();
      setSession(db, uid, { step: "DEP_TYPE", data: {} });
      await ctx.reply("<b>Setor Sampah</b>\nPilih jenis sampah:", { parse_mode: "HTML", reply_markup: kb });
    } else if (data === "smp:prices") {
      await ctx.reply(listWasteTypes(db).map((w) => `${w.code} ${w.name}: ${idr(w.price_per_kg)}/kg`).join("\n"));
    } else if (data === "smp:stats") {
      const s = getEcoStats(db);
      await ctx.reply(`Warga: ${s.memberCount} | Setoran selesai: ${s.completedCount} | Total: ${s.totalKg} kg (${idr(s.totalRp)})`);
    } else if (data.startsWith("smp:type:")) {
      const wtype = data.split(":")[2];
      setSession(db, uid, { step: "DEP_KG", data: { wtype } });
      await ctx.editMessageText("Ketik perkiraan berat sampah dalam <b>kg</b> (contoh: 2.5):", { parse_mode: "HTML" });
    } else if (data.startsWith("smp:mode:")) {
      const mode = data.split(":")[2];
      const sess = getSession(db, uid);
      const member = getMember(db, uid);
      if (!sess || !member) return;
      const dep = createDeposit(db, member, String(sess.data.wtype), Number(sess.data.kg), mode);
      setSession(db, uid, null);
      await ctx.editMessageText(
        `<b>Tiket Setoran Dibuat</b>\nKode: <code>${dep.deposit_code}</code>\n${esc(dep.waste_name)}: ${dep.weight_kg} kg (~${idr(dep.value_rp)} | +${dep.points_earned} poin)`,
        { parse_mode: "HTML" }
      );
    }
  });

  bot.on("message:text", async (ctx) => {
    const uid = ctx.from?.id;
    if (!uid) return;
    const sess = getSession(db, uid);
    if (!sess) {
      await ctx.reply("Ketik /start untuk menu Bank Sampah.");
      return;
    }
    const text = ctx.message.text.trim();
    if (sess.step === "REG_NAME") {
      setSession(db, uid, { step: "REG_ADDR", data: { name: text } });
      await ctx.reply("Ketik <b>Alamat / RT-RW</b> Anda:", { parse_mode: "HTML" });
    } else if (sess.step === "REG_ADDR") {
      const m = upsertMember(db, uid, String(sess.data.name), text);
      setSession(db, uid, null);
      await ctx.reply(`Nasabah terdaftar: <b>${esc(m.full_name)}</b> (${esc(m.rt_address)}).`, { parse_mode: "HTML" });
    } else if (sess.step === "DEP_KG") {
      const kg = Number(text.replace(",", "."));
      if (!Number.isFinite(kg) || kg <= 0) {
        await ctx.reply("Masukkan berat kg positif.");
        return;
      }
      setSession(db, uid, { step: "DEP_MODE", data: { ...sess.data, kg } });
      const kb = new InlineKeyboard()
        .text("Antar Sendiri", "smp:mode:Antar Sendiri")
        .text("Jemput Petugas", "smp:mode:Jemput Petugas");
      await ctx.reply("Pilih metode penyerahan:", { reply_markup: kb });
    }
  });

  return bot;
}
