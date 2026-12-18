const path = require("path");
require("dotenv").config({ path: path.join(__dirname, "..", ".env") });
const { timingSafeEqual } = require("crypto");
const {
  default: makeWASocket,
  useMultiFileAuthState,
  DisconnectReason,
} = require("@whiskeysockets/baileys");
const Pino = require("pino");
const qrcode = require("qrcode-terminal");
const axios = require("axios");
const express = require("express");
const multer = require("multer");

const app = express();
const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 10 * 1024 * 1024, files: 1 } });
const backend = (process.env.FINBOT_BACKEND_URL || process.env.BASE_URL || "http://127.0.0.1:5000").replace(/\/$/, "");
const token = process.env.FINBOT_BOT_TOKEN;
if (process.env.ENV === "production" && !token) {
  throw new Error("Defina FINBOT_BOT_TOKEN em produção.");
}
const headers = token ? { "X-Finbot-Token": token } : {};
const conversas = new Map();
let sock;
let conectado = false;
let iniciando = false;
let reconexao;
let tentativas = 0;

app.use(express.json({ limit: "64kb" }));
app.use((req, res, next) => {
  if (!token) return next();
  const recebido = Buffer.from(req.get("X-Finbot-Token") || "");
  const esperado = Buffer.from(token);
  if (recebido.length !== esperado.length || !timingSafeEqual(recebido, esperado)) {
    return res.status(401).json({ erro: "Não autorizado" });
  }
  next();
});

function jid(numero) {
  if (typeof numero !== "string" || !numero.trim()) throw new Error("Número inválido");
  if (numero.includes("@")) return numero;
  const digitos = numero.replace(/\D/g, "");
  if (!digitos) throw new Error("Número inválido");
  return digitos + "@s.whatsapp.net";
}

function agendarReconexao() {
  if (reconexao) return;
  const atraso = Math.min(5000 * ++tentativas, 120000);
  reconexao = setTimeout(() => {
    reconexao = undefined;
    startBot();
  }, atraso);
}

async function responder(msg, socket) {
  const texto = msg.message?.conversation || msg.message?.extendedTextMessage?.text;
  const chat = msg.key?.remoteJid;
  if (!texto || !chat || msg.key.fromMe || chat.endsWith("@g.us") || chat === "status@broadcast") return;
  const telefone = chat.replace(/@s\.whatsapp\.net$/, "");
  try {
    const resposta = await axios.post(backend + "/mensagem", { telefone, texto }, { headers, timeout: 30000 });
    const itens = Array.isArray(resposta.data?.resposta) ? resposta.data.resposta : [resposta.data?.resposta];
    for (const item of itens) {
      if (typeof item === "string" && item) await socket.sendMessage(chat, { text: item });
      else if (item?.imagem_base64) await socket.sendMessage(chat, {
        image: Buffer.from(item.imagem_base64, "base64"), caption: "Escaneie o QR Code para pagar",
      });
    }
  } catch (err) {
    console.error("Falha ao processar mensagem:", err.message);
    try { await socket.sendMessage(chat, { text: "Ocorreu um erro. Tente novamente." }); }
    catch (erro) { console.error("Falha ao responder:", erro.message); }
  }
}

async function startBot() {
  if (iniciando) return;
  iniciando = true;
  try {
    const { state, saveCreds } = await useMultiFileAuthState(path.join(__dirname, "auth"));
    const socket = makeWASocket({
      logger: Pino({ level: "silent" }), auth: state,
      browser: ["Windows", "Chrome", "121.0.0"],
      syncFullHistory: false, connectTimeoutMs: 60000,
      defaultQueryTimeoutMs: 60000, keepAliveIntervalMs: 10000,
    });
    sock = socket;
    socket.ev.on("creds.update", saveCreds);
    socket.ev.on("connection.update", ({ connection, lastDisconnect, qr }) => {
      if (qr) qrcode.generate(qr, { small: true });
      if (connection === "open") {
        conectado = true;
        tentativas = 0;
        console.log("WhatsApp conectado");
      }
      if (connection === "close") {
        conectado = false;
        const codigo = lastDisconnect?.error?.output?.statusCode;
        console.log("Conexão encerrada:", codigo);
        if (codigo !== DisconnectReason.loggedOut) agendarReconexao();
        else console.error("Sessão encerrada. Faça novo login pelo QR Code.");
      }
    });
    socket.ev.on("messages.upsert", ({ messages, type }) => {
      if (type !== "notify") return;
      for (const msg of messages) {
        const chat = msg.key?.remoteJid;
        if (!chat) continue;
        const anterior = conversas.get(chat) || Promise.resolve();
        const atual = anterior.catch(() => {}).then(() => responder(msg, socket));
        conversas.set(chat, atual);
        atual.finally(() => { if (conversas.get(chat) === atual) conversas.delete(chat); });
      }
    });
  } catch (err) {
    console.error("Falha ao iniciar WhatsApp:", err.message);
    agendarReconexao();
  } finally { iniciando = false; }
}

app.post("/enviar", async (req, res) => {
  if (!conectado) return res.status(503).json({ erro: "WhatsApp desconectado" });
  if (typeof req.body?.mensagem !== "string" || !req.body.mensagem.trim())
    return res.status(400).json({ erro: "Mensagem inválida" });
  try {
    await sock.sendMessage(jid(req.body.numero), { text: req.body.mensagem });
    res.json({ status: "enviado" });
  } catch (err) {
    console.error("Falha no envio:", err.message);
    res.status(500).json({ erro: "Falha no envio" });
  }
});

app.post("/enviar-documento", upload.single("arquivo"), async (req, res) => {
  if (!conectado) return res.status(503).json({ erro: "WhatsApp desconectado" });
  if (!req.file) return res.status(400).json({ erro: "Arquivo ausente" });
  try {
    await sock.sendMessage(jid(req.body.numero), {
      document: req.file.buffer, mimetype: "application/pdf", fileName: "fatura.pdf",
      caption: "Fatura do mês disponível!",
    });
    res.json({ status: "enviado" });
  } catch (err) {
    console.error("Falha no envio de PDF:", err.message);
    res.status(500).json({ erro: "Falha no envio" });
  }
});

app.listen(3000, process.env.BOT_HOST || "127.0.0.1", () => console.log("API do bot na porta 3000"));
startBot();
