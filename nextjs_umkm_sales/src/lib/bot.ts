import { Bot, InlineKeyboard } from "grammy";
import { getConfig, type BotConfig } from "./config";
import { getDb, getRecap, getSession, listProducts, recordSale, setSession, voidSale } from "./db";

function idr(n: number): string {
  return `Rp ${n.toLocaleString("id-ID")}`;
}
function esc(s: string): string {
  return s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

export function createUmkmSalesBot(overrideConfig?: BotConfig): Bot {
  const config = overrideConfig ?? getConfig();
  if (!config.botToken) throw new Error("BOT_TOKEN belum dikonfigurasi.");
  const bot = new Bot(config.botToken);
  const db = getDb(config.dbPath);

  bot.command("start", async (ctx) => {
    const r = getRecap(db, 1);
    const kb = new InlineKeyboard()
      .text("Catat Penjualan", "umkm:sell")
      .text("Rekap Hari Ini", "umkm:recap:1")
      .row()
      .text("Rekap 7 Hari", "umkm:recap:7")
      .text("Katalog Produk", "umkm:produk");
    await ctx.reply(
      `<b>${esc(config.storeName)} (Next.js Webhook)</b>\n\n` +
        `<blockquote>Transaksi Hari Ini: <b>${r.trxCount}</b> | Omzet: <b>${idr(r.revenue)}</b> | Laba: <b>${idr(r.profit)}</b></blockquote>`,
      { parse_mode: "HTML", reply_markup: kb }
    );
  });

  bot.command("help", async (ctx) => {
    await ctx.reply(
      "<b>Perintah Rekapitulasi Penjualan UMKM:</b>\n" +
        "/jual - Wizard catat penjualan\n" +
        "/produk - Katalog SKU &amp; stok\n" +
        "/rekap [1|7|30] - Rekap omzet &amp; laba\n" +
        "/void TRX_CODE - Batalkan transaksi (Admin)",
      { parse_mode: "HTML" }
    );
  });

  bot.command("produk", async (ctx) => {
    const lines = listProducts(db).map(
      (p) => `<code>${p.sku}</code> <b>${esc(p.name)}</b> | ${idr(p.sell_price)} | Stok: <b>${p.stock}</b>`
    );
    await ctx.reply(["<b>Katalog Produk UMKM</b>", "", ...lines].join("\n"), { parse_mode: "HTML" });
  });

  bot.command("rekap", async (ctx) => {
    const days = Number((ctx.match ?? "1").trim()) || 1;
    const r = getRecap(db, days);
    const topLines = r.topProducts.map((t, i) => `${i + 1}. ${esc(t.product_name)} (${t.qty_sum} pcs)`);
    await ctx.reply(
      `<b>Rekap ${days} Hari</b>\nTransaksi: ${r.trxCount} (${r.unitSold} pcs)\nOmzet: <b>${idr(r.revenue)}</b>\nLaba: <b>${idr(r.profit)}</b>` +
        (topLines.length ? `\n\n<b>Terlaris:</b>\n${topLines.join("\n")}` : ""),
      { parse_mode: "HTML" }
    );
  });

  bot.command("jual", async (ctx) => {
    if (!ctx.from) return;
    const kb = new InlineKeyboard();
    for (const p of listProducts(db)) kb.text(`${p.name} (${idr(p.sell_price)})`, `umkm:sku:${p.sku}`).row();
    setSession(db, ctx.from.id, { step: "SKU", data: {} });
    await ctx.reply("<b>Catat Penjualan</b>\nPilih produk:", { parse_mode: "HTML", reply_markup: kb });
  });

  bot.command("void", async (ctx) => {
    if (!ctx.from || (config.adminIds.size > 0 && !config.adminIds.has(ctx.from.id))) {
      await ctx.reply("Akses ditolak.");
      return;
    }
    const res = voidSale(db, ctx.match ?? "");
    await ctx.reply(res ? `Transaksi ${res.trx_code} dibatalkan.` : "Transaksi tidak ditemukan / sudah void.");
  });

  bot.on("callback_query:data", async (ctx) => {
    const data = ctx.callbackQuery.data;
    const uid = ctx.from.id;
    await ctx.answerCallbackQuery();

    if (data === "umkm:sell") {
      const kb = new InlineKeyboard();
      for (const p of listProducts(db)) kb.text(`${p.name} (${idr(p.sell_price)})`, `umkm:sku:${p.sku}`).row();
      setSession(db, uid, { step: "SKU", data: {} });
      await ctx.reply("<b>Catat Penjualan</b>\nPilih produk:", { parse_mode: "HTML", reply_markup: kb });
    } else if (data === "umkm:produk") {
      await ctx.reply(listProducts(db).map((p) => `${p.sku} - ${p.name} (Stok: ${p.stock})`).join("\n"));
    } else if (data.startsWith("umkm:recap:")) {
      const days = Number(data.split(":")[2]) || 1;
      const r = getRecap(db, days);
      await ctx.reply(`<b>Rekap ${days} Hari</b>\nOmzet: <b>${idr(r.revenue)}</b> | Laba: <b>${idr(r.profit)}</b>`, { parse_mode: "HTML" });
    } else if (data.startsWith("umkm:sku:")) {
      const sku = data.split(":")[2];
      setSession(db, uid, { step: "QTY", data: { sku } });
      const kb = new InlineKeyboard().text("1", "umkm:qty:1").text("2", "umkm:qty:2").text("5", "umkm:qty:5");
      await ctx.editMessageText("Pilih atau ketik jumlah terjual:", { reply_markup: kb });
    } else if (data.startsWith("umkm:qty:")) {
      const qty = Number(data.split(":")[2]);
      const sess = getSession(db, uid);
      if (!sess) return;
      setSession(db, uid, { step: "PAY", data: { ...sess.data, qty } });
      const kb = new InlineKeyboard().text("Tunai", "umkm:pay:Tunai").text("QRIS", "umkm:pay:QRIS").text("Transfer", "umkm:pay:Transfer");
      await ctx.editMessageText("Pilih metode pembayaran:", { reply_markup: kb });
    } else if (data.startsWith("umkm:pay:")) {
      const pay = data.split(":")[2];
      const sess = getSession(db, uid);
      if (!sess) return;
      try {
        const s = recordSale(db, String(sess.data.sku), Number(sess.data.qty), pay, uid);
        setSession(db, uid, null);
        await ctx.editMessageText(
          `<b>Transaksi Tercatat</b>\nKode: <code>${s.trx_code}</code>\n${esc(s.product_name)} x${s.qty}\nOmzet: <b>${idr(s.revenue)}</b> | Laba: <b>${idr(s.profit)}</b>`,
          { parse_mode: "HTML" }
        );
      } catch (err) {
        await ctx.reply(err instanceof Error ? err.message : "Gagal mencatat.");
      }
    }
  });

  bot.on("message:text", async (ctx) => {
    const uid = ctx.from?.id;
    if (!uid) return;
    const sess = getSession(db, uid);
    if (!sess) {
      await ctx.reply("Ketik /start untuk kasir & rekap penjualan UMKM.");
      return;
    }
    if (sess.step === "QTY") {
      const qty = Number(ctx.message.text.trim());
      if (!Number.isInteger(qty) || qty <= 0) {
        await ctx.reply("Masukkan jumlah bulat positif.");
        return;
      }
      setSession(db, uid, { step: "PAY", data: { ...sess.data, qty } });
      const kb = new InlineKeyboard().text("Tunai", "umkm:pay:Tunai").text("QRIS", "umkm:pay:QRIS").text("Transfer", "umkm:pay:Transfer");
      await ctx.reply("Pilih metode pembayaran:", { reply_markup: kb });
    }
  });

  return bot;
}
