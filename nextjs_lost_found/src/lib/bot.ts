import { Bot, InlineKeyboard } from "grammy";
import { getConfig, type BotConfig } from "./config";
import {
  CATEGORIES,
  addClaim,
  createReport,
  findMatches,
  getDb,
  getMetrics,
  getSession,
  searchReports,
  setSession,
} from "./db";

function esc(s: string): string {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

export function createLostFoundBot(overrideConfig?: BotConfig): Bot {
  const config = overrideConfig ?? getConfig();
  if (!config.botToken) throw new Error("BOT_TOKEN belum dikonfigurasi.");
  const bot = new Bot(config.botToken);
  const db = getDb(config.dbPath);

  bot.command("start", async (ctx) => {
    const m = getMetrics(db);
    const kb = new InlineKeyboard()
      .text("Lapor Hilang", "lf:new:HILANG")
      .text("Lapor Temuan", "lf:new:TEMUAN")
      .row()
      .text(`Daftar Hilang (${m.lost})`, "lf:list:HILANG")
      .text(`Daftar Temuan (${m.found})`, "lf:list:TEMUAN");

    await ctx.reply(
      `<b>${esc(config.orgName)} (Next.js Webhook)</b>\n\n` +
        `<blockquote>Hilang: <b>${m.lost}</b> | Temuan: <b>${m.found}</b> | Klaim: <b>${m.claims}</b></blockquote>`,
      { parse_mode: "HTML", reply_markup: kb }
    );
  });

  bot.command("help", async (ctx) => {
    await ctx.reply(
      "<b>Perintah Pelaporan Barang Hilang:</b>\n" +
        "/lapor_hilang - Form laporan barang hilang\n" +
        "/lapor_temuan - Form laporan barang temuan\n" +
        "/cari_barang KATA - Cari laporan\n" +
        "/klaim KODE CIRI - Ajukan klaim kepemilikan",
      { parse_mode: "HTML" }
    );
  });

  for (const [cmd, rtype] of [
    ["lapor_hilang", "HILANG"],
    ["lapor_temuan", "TEMUAN"],
  ] as const) {
    bot.command(cmd, async (ctx) => {
      if (!ctx.from) return;
      const kb = new InlineKeyboard();
      for (const c of CATEGORIES) kb.text(c, `lf:cat:${c}`).row();
      setSession(db, ctx.from.id, { step: "CAT", data: { rtype } });
      await ctx.reply(`<b>Lapor Barang ${rtype}</b>\nPilih kategori:`, {
        parse_mode: "HTML",
        reply_markup: kb,
      });
    });
  }

  bot.command("cari_barang", async (ctx) => {
    const items = searchReports(db, ctx.match ?? "");
    if (!items.length) {
      await ctx.reply("Tidak ada laporan yang cocok.");
      return;
    }
    await ctx.reply(
      items.map((r) => `<code>${r.report_code}</code> [${r.report_type}] <b>${esc(r.item_name)}</b> - ${esc(r.location)}`).join("\n"),
      { parse_mode: "HTML" }
    );
  });

  bot.command("klaim", async (ctx) => {
    if (!ctx.from) return;
    const parts = (ctx.match ?? "").trim().split(/\s+/);
    if (parts.length < 2) {
      await ctx.reply("Format: /klaim KODE_LAPORAN ciri_bukti");
      return;
    }
    const [code, ...proof] = parts;
    const ok = addClaim(db, code, ctx.from.id, proof.join(" "));
    await ctx.reply(ok ? `Klaim untuk ${code.toUpperCase()} dicatat.` : "Kode laporan tidak ditemukan.");
  });

  bot.on("callback_query:data", async (ctx) => {
    const data = ctx.callbackQuery.data;
    const uid = ctx.from.id;
    await ctx.answerCallbackQuery();

    if (data.startsWith("lf:new:")) {
      const rtype = data.split(":")[2];
      const kb = new InlineKeyboard();
      for (const c of CATEGORIES) kb.text(c, `lf:cat:${c}`).row();
      setSession(db, uid, { step: "CAT", data: { rtype } });
      await ctx.reply(`<b>Lapor Barang ${rtype}</b>\nPilih kategori:`, { parse_mode: "HTML", reply_markup: kb });
    } else if (data.startsWith("lf:list:")) {
      const rtype = data.split(":")[2];
      const items = searchReports(db, "", rtype);
      await ctx.reply(
        items.length
          ? items.map((r) => `<code>${r.report_code}</code> <b>${esc(r.item_name)}</b> (${esc(r.location)})`).join("\n")
          : `Belum ada laporan ${rtype}.`,
        { parse_mode: "HTML" }
      );
    } else if (data.startsWith("lf:cat:")) {
      const cat = data.split(":")[2];
      const sess = getSession(db, uid);
      if (!sess) return;
      setSession(db, uid, { step: "NAME", data: { ...sess.data, cat } });
      await ctx.editMessageText("Ketik <b>nama barang</b>:", { parse_mode: "HTML" });
    }
  });

  bot.on("message", async (ctx) => {
    const uid = ctx.from?.id;
    if (!uid) return;
    const sess = getSession(db, uid);
    if (!sess) {
      if (ctx.message.text) await ctx.reply("Ketik /start untuk menu barang hilang & temuan.");
      return;
    }

    const text = ctx.message.text?.trim() ?? "";
    if (sess.step === "NAME" && text) {
      setSession(db, uid, { step: "LOC", data: { ...sess.data, name: text } });
      await ctx.reply("Ketik <b>lokasi kejadian</b>:", { parse_mode: "HTML" });
    } else if (sess.step === "LOC" && text) {
      setSession(db, uid, { step: "DESC", data: { ...sess.data, loc: text } });
      await ctx.reply("Ketik <b>ciri-ciri/deskripsi barang</b>:", { parse_mode: "HTML" });
    } else if (sess.step === "DESC" && text) {
      setSession(db, uid, { step: "CONTACT", data: { ...sess.data, desc: text } });
      await ctx.reply("Ketik <b>kontak pelapor</b> (WA / @username):", { parse_mode: "HTML" });
    } else if (sess.step === "CONTACT" && text) {
      setSession(db, uid, { step: "PHOTO", data: { ...sess.data, contact: text } });
      await ctx.reply("Kirim <b>foto barang</b> atau ketik <code>lewati</code>:", { parse_mode: "HTML" });
    } else if (sess.step === "PHOTO") {
      const photoId = ctx.message.photo ? ctx.message.photo[ctx.message.photo.length - 1].file_id : null;
      if (!photoId && !["lewati", "skip", "-"].includes(text.toLowerCase())) {
        await ctx.reply("Kirim foto atau ketik <code>lewati</code>.", { parse_mode: "HTML" });
        return;
      }
      const rep = createReport(
        db,
        sess.data.rtype,
        sess.data.name,
        sess.data.cat,
        sess.data.loc,
        sess.data.desc,
        sess.data.contact,
        uid,
        photoId
      );
      setSession(db, uid, null);
      const matches = findMatches(db, rep);
      const matchText = matches.length
        ? "\n\n<b>Kemungkinan Cocok:</b>\n" + matches.map((m) => `- <code>${m.report_code}</code> ${esc(m.item_name)}`).join("\n")
        : "";
      await ctx.reply(
        `<b>Laporan Tersimpan!</b>\nKode: <code>${rep.report_code}</code> [${rep.report_type}] ${esc(rep.item_name)}${matchText}`,
        { parse_mode: "HTML" }
      );
    }
  });

  return bot;
}
