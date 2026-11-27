import { Bot, InlineKeyboard } from "grammy";
import { getConfig, type BotConfig } from "./config";
import {
  distributeHarvest,
  getDb,
  getSession,
  getSummary,
  listPlots,
  recordHarvest,
  setSession,
} from "./db";

function idr(n: number): string {
  return `Rp ${n.toLocaleString("id-ID")}`;
}

function esc(s: string): string {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

export function createHarvestBot(overrideConfig?: BotConfig): Bot {
  const config = overrideConfig ?? getConfig();
  if (!config.botToken) throw new Error("BOT_TOKEN belum dikonfigurasi.");

  const bot = new Bot(config.botToken);
  const db = getDb(config.dbPath);

  bot.command("start", async (ctx) => {
    const s = getSummary(db);
    const kb = new InlineKeyboard()
      .text("Catat Hasil Panen", "panen:new")
      .text("Rekapitulasi Panen", "panen:summary")
      .row()
      .text("Daftar Blok Lahan", "panen:plots");

    await ctx.reply(
      `<b>${esc(config.coopName)} (Next.js Webhook)</b>\n\n` +
        `<blockquote>Blok Lahan: <b>${s.plotsCount}</b> | Batch Panen: <b>${s.batchesCount}</b>\n` +
        `Terdistribusi: <b>${s.soldKg} kg</b> (${idr(s.revenue)})</blockquote>`,
      { parse_mode: "HTML", reply_markup: kb }
    );
  });

  bot.command("help", async (ctx) => {
    await ctx.reply(
      "<b>Perintah Manajemen Hasil Panen:</b>\n" +
        "/lahan - Daftar blok lahan\n" +
        "/catat_panen - Wizard input hasil panen\n" +
        "/rekap_panen - Rekap tonase &amp; stok sisa\n" +
        "/distribusi KODE KG HARGA PEMBELI - Catat penjualan panen (Admin)",
      { parse_mode: "HTML" }
    );
  });

  bot.command("lahan", async (ctx) => {
    const lines = listPlots(db).map(
      (p) => `<code>${esc(p.code)}</code> <b>${esc(p.name)}</b> | ${esc(p.commodity)} (${p.area_ha} ha)`
    );
    await ctx.reply(["<b>Daftar Blok Lahan</b>", "", ...lines].join("\n"), { parse_mode: "HTML" });
  });

  bot.command("rekap_panen", async (ctx) => {
    const s = getSummary(db);
    const rows = s.byCommodity.length
      ? s.byCommodity.map((r) => `- <b>${esc(r.commodity)}</b>: ${r.total_kg} kg (sisa ${r.stock_kg} kg)`)
      : ["Belum ada catatan panen."];
    await ctx.reply(
      ["<b>Rekapitulasi Hasil Panen</b>", "", ...rows, "", `Penjualan: ${s.soldKg} kg (${idr(s.revenue)})`].join("\n"),
      { parse_mode: "HTML" }
    );
  });

  bot.command("catat_panen", async (ctx) => {
    if (!ctx.from) return;
    const kb = new InlineKeyboard();
    for (const p of listPlots(db)) {
      kb.text(`${p.code} | ${p.commodity}`, `panen:plot:${p.code}`).row();
    }
    setSession(db, ctx.from.id, { step: "PLOT", data: {} });
    await ctx.reply("<b>Input Hasil Panen</b>\nPilih blok lahan:", {
      parse_mode: "HTML",
      reply_markup: kb,
    });
  });

  bot.command("distribusi", async (ctx) => {
    if (!ctx.from || (config.adminIds.size > 0 && !config.adminIds.has(ctx.from.id))) {
      await ctx.reply("Akses ditolak. Khusus admin panen.");
      return;
    }
    const parts = (ctx.match ?? "").trim().split(/\s+/);
    if (parts.length < 4) {
      await ctx.reply("Format: /distribusi KODE_PANEN KG HARGA_KG NAMA_PEMBELI");
      return;
    }
    const [code, kgRaw, priceRaw, ...buyerParts] = parts;
    try {
      const { updated, totalValue } = distributeHarvest(
        db,
        code,
        buyerParts.join(" "),
        Number(kgRaw),
        Number(priceRaw),
        ctx.from.id
      );
      await ctx.reply(
        `Distribusi <code>${esc(updated.harvest_code)}</code> dicatat (${idr(totalValue)}). Sisa: <b>${updated.remaining_kg} kg</b>`,
        { parse_mode: "HTML" }
      );
    } catch (err) {
      await ctx.reply(err instanceof Error ? err.message : "Gagal mencatat distribusi.");
    }
  });

  bot.on("callback_query:data", async (ctx) => {
    const data = ctx.callbackQuery.data;
    const uid = ctx.from.id;
    await ctx.answerCallbackQuery();

    if (data === "panen:new") {
      const kb = new InlineKeyboard();
      for (const p of listPlots(db)) kb.text(`${p.code} | ${p.commodity}`, `panen:plot:${p.code}`).row();
      setSession(db, uid, { step: "PLOT", data: {} });
      await ctx.reply("<b>Input Hasil Panen</b>\nPilih blok lahan:", { parse_mode: "HTML", reply_markup: kb });
    } else if (data === "panen:summary") {
      const s = getSummary(db);
      await ctx.reply(
        s.byCommodity.length
          ? s.byCommodity.map((r) => `- ${r.commodity}: ${r.total_kg} kg (sisa ${r.stock_kg} kg)`).join("\n")
          : "Belum ada catatan panen."
      );
    } else if (data === "panen:plots") {
      await ctx.reply(listPlots(db).map((p) => `${p.code} - ${p.name} (${p.commodity})`).join("\n"));
    } else if (data.startsWith("panen:plot:")) {
      const plotCode = data.split(":")[2];
      setSession(db, uid, { step: "KG", data: { plotCode } });
      await ctx.editMessageText("Ketik berat hasil panen dalam <b>kg</b> (contoh: 750):", { parse_mode: "HTML" });
    } else if (data.startsWith("panen:grade:")) {
      const grade = data.split(":")[2];
      const sess = getSession(db, uid);
      if (!sess) return;
      setSession(db, uid, { step: "MOISTURE", data: { ...sess.data, grade } });
      await ctx.editMessageText("Ketik kadar air (%) atau <code>0</code>:", { parse_mode: "HTML" });
    }
  });

  bot.on("message:text", async (ctx) => {
    const uid = ctx.from?.id;
    if (!uid) return;
    const sess = getSession(db, uid);
    if (!sess) {
      await ctx.reply("Ketik /start untuk membuka menu manajemen hasil panen.");
      return;
    }
    const text = ctx.message.text.trim();
    if (sess.step === "KG") {
      const kg = Number(text.replace(",", "."));
      if (!Number.isFinite(kg) || kg <= 0) {
        await ctx.reply("Masukkan berat kg positif.");
        return;
      }
      setSession(db, uid, { step: "GRADE", data: { ...sess.data, kg } });
      const kb = new InlineKeyboard()
        .text("Grade A", "panen:grade:A")
        .text("Grade B", "panen:grade:B")
        .text("Grade C", "panen:grade:C");
      await ctx.reply("Pilih mutu / grade:", { reply_markup: kb });
    } else if (sess.step === "MOISTURE") {
      const ka = Number(text.replace(",", "."));
      if (!Number.isFinite(ka) || ka < 0 || ka > 100) {
        await ctx.reply("Masukkan kadar air 0 - 100.");
        return;
      }
      const rec = recordHarvest(
        db,
        String(sess.data.plotCode),
        Number(sess.data.kg),
        String(sess.data.grade),
        ka,
        uid
      );
      setSession(db, uid, null);
      await ctx.reply(
        `<b>Hasil Panen Disimpan</b>\nKode: <code>${esc(rec.harvest_code)}</code>\n` +
          `${esc(rec.commodity)}: <b>${rec.gross_kg} kg</b> | Grade ${rec.grade} | KA ${rec.moisture_pct}%`,
        { parse_mode: "HTML" }
      );
    }
  });

  return bot;
}
