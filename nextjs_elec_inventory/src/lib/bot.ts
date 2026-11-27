import { Bot, InlineKeyboard } from "grammy";
import { getConfig, type BotConfig } from "./config";
import { addUnit, getDb, getMetrics, getSerial, listDevices, listSerialsByStatus, updateUnitStatus } from "./db";

function idr(n: number): string {
  return `Rp ${n.toLocaleString("id-ID")}`;
}
function esc(s: string): string {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

export function createElecInventoryBot(overrideConfig?: BotConfig): Bot {
  const config = overrideConfig ?? getConfig();
  if (!config.botToken) throw new Error("BOT_TOKEN belum dikonfigurasi.");
  const bot = new Bot(config.botToken);
  const db = getDb(config.dbPath);

  bot.command("start", async (ctx) => {
    const m = getMetrics(db);
    const kb = new InlineKeyboard()
      .text(`Katalog (${m.totalSku})`, "elc:katalog")
      .text(`Menipis (${m.lowStock})`, "elc:low")
      .row()
      .text(`Unit Servis (${m.inService})`, "elc:servis");
    await ctx.reply(
      `<b>${esc(config.warehouseName)} (Next.js Webhook)</b>\n\n` +
        `<blockquote>Total SKU: <b>${m.totalSku}</b> | Menipis: <b>${m.lowStock}</b> | Servis: <b>${m.inService}</b></blockquote>\n` +
        `Gunakan /cek_sn SERIAL untuk melacak unit fisik &amp; garansi.`,
      { parse_mode: "HTML", reply_markup: kb }
    );
  });

  bot.command("help", async (ctx) => {
    await ctx.reply(
      "<b>Perintah Inventory Elektronik:</b>\n" +
        "/katalog - Daftar SKU, stok, rak, garansi\n" +
        "/menipis - SKU di bawah stok minimum\n" +
        "/cek_sn SERIAL - Lacak nomor seri\n" +
        "/servis - Daftar unit dalam perbaikan\n" +
        "/tambah_unit SKU SERIAL (Admin)\n" +
        "/keluar_unit SERIAL STATUS PEMEGANG (Admin)",
      { parse_mode: "HTML" }
    );
  });

  bot.command("katalog", async (ctx) => {
    const lines = listDevices(db).map(
      (d) =>
        `<code>${d.sku}</code> <b>${esc(d.name)}</b>${d.stock <= d.min_stock ? " [MENIPIS]" : ""}\n` +
        `  Stok: <b>${d.stock}</b> (min ${d.min_stock}) | ${esc(d.location)} | Garansi ${d.warranty_months} bln | ${idr(d.unit_price)}`
    );
    await ctx.reply(["<b>Katalog Inventory Elektronik</b>", "", ...lines].join("\n"), { parse_mode: "HTML" });
  });

  bot.command("menipis", async (ctx) => {
    const lows = listDevices(db, true);
    await ctx.reply(
      lows.length
        ? lows.map((d) => `- <code>${d.sku}</code> ${esc(d.name)}: <b>${d.stock}</b> (min ${d.min_stock})`).join("\n")
        : "Semua SKU aman.",
      { parse_mode: "HTML" }
    );
  });

  bot.command("servis", async (ctx) => {
    const list = listSerialsByStatus(db, "Servis");
    await ctx.reply(
      list.length
        ? list.map((u) => `- <code>${u.serial_no}</code> (${u.sku}) | ${esc(u.holder)}`).join("\n")
        : "Tidak ada unit dalam servis.",
      { parse_mode: "HTML" }
    );
  });

  bot.command("cek_sn", async (ctx) => {
    const sn = (ctx.match ?? "").trim();
    if (!sn) {
      await ctx.reply("Format: /cek_sn SERIAL_NUMBER");
      return;
    }
    const unit = getSerial(db, sn);
    if (!unit) {
      await ctx.reply("Nomor seri tidak ditemukan.");
      return;
    }
    await ctx.reply(
      `<b>Unit Elektronik</b>\nSerial: <code>${esc(unit.serial_no)}</code>\nSKU: <code>${unit.sku}</code>\nStatus: <b>${esc(unit.status)}</b>\nPemegang: ${esc(unit.holder)}\nGaransi s/d: ${unit.warranty_until}`,
      { parse_mode: "HTML" }
    );
  });

  bot.command("tambah_unit", async (ctx) => {
    if (!ctx.from || (config.adminIds.size > 0 && !config.adminIds.has(ctx.from.id))) {
      await ctx.reply("Akses ditolak.");
      return;
    }
    const [sku, sn] = (ctx.match ?? "").trim().split(/\s+/);
    if (!sku || !sn) {
      await ctx.reply("Format: /tambah_unit SKU SERIAL");
      return;
    }
    try {
      const { dev, unit } = addUnit(db, sku, sn, ctx.from.id);
      await ctx.reply(`Unit <code>${unit.serial_no}</code> ditambahkan. Stok ${dev.sku}: <b>${dev.stock}</b>`, { parse_mode: "HTML" });
    } catch (err) {
      await ctx.reply(err instanceof Error ? err.message : "Gagal.");
    }
  });

  bot.command("keluar_unit", async (ctx) => {
    if (!ctx.from || (config.adminIds.size > 0 && !config.adminIds.has(ctx.from.id))) {
      await ctx.reply("Akses ditolak.");
      return;
    }
    const [sn, status, ...holderParts] = (ctx.match ?? "").trim().split(/\s+/);
    if (!sn || !status || holderParts.length === 0) {
      await ctx.reply("Format: /keluar_unit SERIAL Terjual|Dipinjam|Servis|Tersedia PEMEGANG");
      return;
    }
    try {
      const { dev, unit } = updateUnitStatus(db, sn, status, holderParts.join(" "), ctx.from.id);
      await ctx.reply(`Status <code>${unit.serial_no}</code> -> <b>${unit.status}</b>. Stok ${dev.sku}: <b>${dev.stock}</b>`, { parse_mode: "HTML" });
    } catch (err) {
      await ctx.reply(err instanceof Error ? err.message : "Gagal.");
    }
  });

  bot.on("callback_query:data", async (ctx) => {
    await ctx.answerCallbackQuery();
    const d = ctx.callbackQuery.data;
    if (d === "elc:katalog") {
      await ctx.reply(listDevices(db).map((x) => `${x.sku} | ${x.name}: ${x.stock} unit`).join("\n"));
    } else if (d === "elc:low") {
      const lows = listDevices(db, true);
      await ctx.reply(lows.length ? lows.map((x) => `${x.sku} ${x.name}: ${x.stock}`).join("\n") : "Semua aman.");
    } else if (d === "elc:servis") {
      const srv = listSerialsByStatus(db, "Servis");
      await ctx.reply(srv.length ? srv.map((u) => `${u.serial_no} (${u.sku}) - ${u.holder}`).join("\n") : "Tidak ada.");
    }
  });

  return bot;
}
