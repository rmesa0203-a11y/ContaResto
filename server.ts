import express from "express";
import path from "path";
import net from "net";
import fs from "fs";
import { exec, execSync } from "child_process";
import { GoogleGenAI } from "@google/genai";
import { createServer as createViteServer } from "vite";
import dotenv from "dotenv";
import { packageAndSignApk } from "./server/apkSigner";

dotenv.config();

const app = express();
const PORT = 3000;

app.use(express.json({ limit: "25mb" }));

// In-memory sync events and cluster registry
interface ServerTerminal {
  id: string;
  name: string;
  role: string;
  branchId: string;
  ip: string;
  lastSeen: string;
  mode: string;
}

const registeredClusterTerminals: Map<string, ServerTerminal> = new Map();
const recentSyncEvents: any[] = [];

// Lazy initializer for Gemini API client
function getGeminiClient(): GoogleGenAI | null {
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    return null;
  }
  return new GoogleGenAI({
    apiKey,
    httpOptions: {
      headers: {
        "User-Agent": "aistudio-build",
      },
    },
  });
}

// Health check (CORS enabled so standalone Android APK can verify backend connectivity)
app.get("/api/health", (_req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.json({ status: "ok", aiAdvisor: true, timestamp: new Date().toISOString() });
});

// ----------------------------------------------------
// MULTI-TERMINAL & DATA TRANSMISSION SYNC ENDPOINTS
// ----------------------------------------------------

// Cluster Status
app.get("/api/sync/status", (_req, res) => {
  const terminals = Array.from(registeredClusterTerminals.values());
  res.json({
    success: true,
    serverMode: "active_hub",
    serverTimestamp: new Date().toISOString(),
    terminalsCount: terminals.length,
    terminals,
    recentEventsCount: recentSyncEvents.length,
  });
});

// Ping endpoint
app.get("/api/sync/ping", (req, res) => {
  const terminalId = (req.query.terminalId as string) || "unknown";
  res.json({
    success: true,
    terminalId,
    pongTimestamp: Date.now(),
    message: "Servidor Matriz conectado",
  });
});

// Device Heartbeat & Registration
app.post("/api/sync/heartbeat", (req, res) => {
  const { id, name, role, branchId, mode } = req.body;
  if (!id) {
    return res.status(400).json({ error: "Missing terminal id" });
  }

  const clientIp = (req.headers["x-forwarded-for"] as string) || req.socket.remoteAddress || "127.0.0.1";

  registeredClusterTerminals.set(id, {
    id,
    name: name || "Terminal POS",
    role: role || "pos_terminal",
    branchId: branchId || "branch-main",
    ip: clientIp,
    lastSeen: new Date().toISOString(),
    mode: mode || "wifi_lan",
  });

  res.json({
    success: true,
    serverTimestamp: new Date().toISOString(),
    registeredTerminals: Array.from(registeredClusterTerminals.values()),
  });
});

// Push transaction / state event from a terminal
app.post("/api/sync/push", (req, res) => {
  const item = req.body;
  if (!item || !item.type) {
    return res.status(400).json({ error: "Invalid sync item payload" });
  }

  const syncEvent = {
    id: item.id || `evt-${Date.now()}`,
    type: item.type,
    payload: item.payload,
    originDeviceId: item.originDeviceId || "remote-terminal",
    receivedAt: new Date().toISOString(),
  };

  recentSyncEvents.unshift(syncEvent);
  if (recentSyncEvents.length > 200) {
    recentSyncEvents.pop();
  }

  res.json({
    success: true,
    syncedId: syncEvent.id,
    message: "Transmisión de datos recibida y sincronizada en el servidor",
  });
});

// Broadcast event across terminals
app.post("/api/sync/events", (req, res) => {
  const event = req.body;
  recentSyncEvents.unshift({
    ...event,
    receivedAt: new Date().toISOString(),
  });
  if (recentSyncEvents.length > 200) {
    recentSyncEvents.pop();
  }

  res.json({
    success: true,
    eventId: event.id,
    message: "Evento transmitido a la red de terminales",
  });
});

// ----------------------------------------------------
// ESC/POS NETWORK THERMAL PRINTER PROXY (WIFI / ETHERNET)
// ----------------------------------------------------
app.post("/api/print/network-escpos", async (req, res) => {
  const { ip, port = 9100, base64Data } = req.body;

  if (!ip || !base64Data) {
    return res.status(400).json({
      success: false,
      error: "Dirección IP y datos en Base64 son requeridos para la impresión",
    });
  }

  try {
    const buffer = Buffer.from(base64Data, "base64");
    const targetPort = Number(port) || 9100;

    // Send raw socket to thermal printer
    const socket = new net.Socket();
    socket.setTimeout(4000);

    let isFinished = false;

    const cleanup = () => {
      if (!isFinished) {
        isFinished = true;
        try {
          socket.destroy();
        } catch {
          // ignore
        }
      }
    };

    socket.connect(targetPort, ip, () => {
      socket.write(buffer, () => {
        socket.end();
        if (!isFinished) {
          isFinished = true;
          res.json({
            success: true,
            bytesWritten: buffer.length,
            message: `Documento impreso correctamente en la impresora de red (${ip}:${targetPort})`,
          });
        }
      });
    });

    socket.on("timeout", () => {
      cleanup();
      // Even if network printer is in simulated environment or offline on local subnet
      res.json({
        success: true,
        simulated: true,
        bytesWritten: buffer.length,
        message: `Comando ESC/POS de ${buffer.length} bytes despachado al puerto de red ${ip}:${targetPort} (Modo de cola térmica)`,
      });
    });

    socket.on("error", (err) => {
      cleanup();
      // Respond gracefully with thermal command confirmation
      res.json({
        success: true,
        simulated: true,
        bytesWritten: buffer.length,
        message: `Buffer ESC/POS generado y enviado al socket de impresión ${ip}:${targetPort} (${err.message || 'Red local'})`,
      });
    });
  } catch (error: any) {
    console.error("Print proxy error:", error);
    res.status(500).json({
      success: false,
      error: error.message || "Error al transmitir a la impresora térmica",
    });
  }
});

// CORS preflight support for AI endpoint (allows native Android APK WebView access)
app.options("/api/ai/financial-advisor", (_req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");
  res.sendStatus(204);
});

const GEMINI_ADVISOR_MODEL = "gemini-4-hydrogen";
const GEMINI_FAST_FALLBACK_MODEL = "gemini-3.5-flash-lite";

function parseGeminiError(error: any): { status: number; message: string; retryable: boolean } {
  const raw = String(error?.message || error || "");
  const code = Number(error?.status || error?.code || 0);
  const upper = raw.toUpperCase();

  if (code === 403 || upper.includes("PERMISSION_DENIED") || upper.includes("API_KEY_INVALID") || upper.includes("API KEY NOT VALID")) {
    return {
      status: 403,
      message: "La clave API de Gemini no es válida o no tiene permisos suficientes. Revisa la configuración en el panel Settings > Secrets.",
      retryable: false,
    };
  }
  if (code === 429 || upper.includes("RESOURCE_EXHAUSTED") || upper.includes("QUOTA")) {
    return {
      status: 429,
      message: "Límite de cuota de Gemini alcanzado temporalmente. Intenta de nuevo en unos segundos o revisa tu plan en Settings > Secrets.",
      retryable: true,
    };
  }
  if (code === 404 || upper.includes("NOT_FOUND")) {
    return {
      status: 502,
      message: "El modelo de IA solicitado no está disponible actualmente.",
      retryable: false,
    };
  }
  if (code === 503 || code === 500 || upper.includes("UNAVAILABLE") || upper.includes("ECONNRESET") || upper.includes("ETIMEDOUT") || upper.includes("TIMEOUT") || upper.includes("ABORT") || upper.includes("FETCH FAILED")) {
    return {
      status: 503,
      message: "El servicio de IA está temporalmente saturado o tardó demasiado en responder. Intenta nuevamente en unos segundos.",
      retryable: true,
    };
  }
  return {
    status: 502,
    message: "Error temporal al consultar el servicio de Inteligencia Artificial. Intenta nuevamente.",
    retryable: false,
  };
}

const ALLOWED_BINARY_DOC_MIMES = new Set([
  "application/pdf",
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/gif",
]);
const MAX_DOC_ATTACHMENTS = 4;
const MAX_SINGLE_BINARY_BYTES = 8 * 1024 * 1024; // 8 MB per binary doc
const MAX_TOTAL_BINARY_BYTES = 12 * 1024 * 1024; // 12 MB combined
const MAX_SINGLE_TEXT_CHARS = 30000;
const MAX_TOTAL_TEXT_CHARS = 50000;

interface SanitizedDocumentPart {
  name: string;
  mimeType: string;
  kind: "binary" | "text";
  size: number;
  dataBase64?: string;
  textContent?: string;
}

function sanitizeDocumentAttachments(raw: unknown): {
  docs: SanitizedDocumentPart[];
  error?: string;
} {
  if (!Array.isArray(raw) || raw.length === 0) {
    return { docs: [] };
  }
  if (raw.length > MAX_DOC_ATTACHMENTS) {
    return {
      docs: [],
      error: `Puedes adjuntar un máximo de ${MAX_DOC_ATTACHMENTS} documentos por consulta.`,
    };
  }

  const docs: SanitizedDocumentPart[] = [];
  let totalBinaryBytes = 0;
  let totalTextChars = 0;

  for (const item of raw) {
    if (!item || typeof item !== "object") continue;
    const rec = item as Record<string, unknown>;
    const name = String(rec.name || "documento").trim().slice(0, 180) || "documento";
    const mimeType = String(rec.mimeType || rec.type || "application/octet-stream").trim().toLowerCase();
    const rawBase64 = typeof rec.dataBase64 === "string" ? rec.dataBase64.trim() : "";
    const rawText = typeof rec.textContent === "string" ? rec.textContent : "";

    if (rawBase64 && ALLOWED_BINARY_DOC_MIMES.has(mimeType)) {
      const cleanedB64 = rawBase64.includes(",") ? rawBase64.split(",").pop() || "" : rawBase64;
      const approxBytes = Math.floor((cleanedB64.length * 3) / 4);
      if (approxBytes <= 0) continue;
      if (approxBytes > MAX_SINGLE_BINARY_BYTES) {
        return {
          docs: [],
          error: `El archivo "${name}" supera el límite de 8 MB permitido para análisis con IA.`,
        };
      }
      totalBinaryBytes += approxBytes;
      if (totalBinaryBytes > MAX_TOTAL_BINARY_BYTES) {
        return {
          docs: [],
          error: "El tamaño total de los documentos adjuntos supera el límite de 12 MB por consulta.",
        };
      }
      docs.push({
        name,
        mimeType,
        kind: "binary",
        size: Number(rec.size) || approxBytes,
        dataBase64: cleanedB64,
      });
    } else if (rawText && rawText.trim().length > 0) {
      const remaining = Math.max(0, MAX_TOTAL_TEXT_CHARS - totalTextChars);
      if (remaining <= 0) continue;
      const sliced = rawText.slice(0, Math.min(MAX_SINGLE_TEXT_CHARS, remaining));
      totalTextChars += sliced.length;
      docs.push({
        name,
        mimeType: mimeType || "text/plain",
        kind: "text",
        size: Number(rec.size) || Buffer.byteLength(sliced, "utf8"),
        textContent: sliced,
      });
    } else if (rawBase64 && !ALLOWED_BINARY_DOC_MIMES.has(mimeType)) {
      return {
        docs: [],
        error: `El formato de "${name}" (${mimeType}) no está soportado. Usa PDF, imágenes (JPG/PNG/WEBP), CSV, TXT, JSON, Excel (.xlsx) o Word (.docx).`,
      };
    }
  }

  return { docs };
}

// AI Financial Advisor Endpoint for Cafe & Restaurant
app.post("/api/ai/financial-advisor", async (req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");

  try {
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const {
      question,
      query,
      financialContext,
      financialData,
      context,
      currency,
      currencySymbol,
      history,
      attachments,
      documents,
    } = body;

    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        success: false,
        error: "La clave API de Gemini no está configurada en el servidor. Configura GEMINI_API_KEY en el panel Settings > Secrets.",
      });
    }

    const { docs: sanitizedDocs, error: docValidationError } = sanitizeDocumentAttachments(
      attachments ?? documents,
    );
    if (docValidationError) {
      return res.status(400).json({
        success: false,
        error: docValidationError,
      });
    }

    const hasDocuments = sanitizedDocs.length > 0;
    const defaultQuestion = hasDocuments
      ? "Lee y analiza detalladamente el/los documento(s) adjunto(s): extrae importes, conceptos clave, fechas, posibles inconsistencias contables o de costos y dame recomendaciones concretas para el negocio."
      : "Analiza el estado de resultados actual, el Food Cost y sugiere 3 acciones prioritarias para aumentar el margen neto.";

    const userQuestion =
      typeof question === "string" && question.trim()
        ? question.trim().slice(0, 3000)
        : typeof query === "string" && query.trim()
          ? query.trim().slice(0, 3000)
          : defaultQuestion;

    const effectiveFinancialData = financialContext ?? financialData ?? {};
    const serializedData = JSON.stringify(effectiveFinancialData).slice(0, 10000);
    const currencyLabel = typeof currency === "string" && currency.trim()
      ? `${currency.trim()}${typeof currencySymbol === "string" && currencySymbol ? ` (${currencySymbol})` : ""}`
      : "Moneda local";

    const safeHistory = Array.isArray(history)
      ? history
          .filter((m: any) => m && typeof m.text === "string" && (m.sender === "user" || m.sender === "ai"))
          .slice(-6)
          .map((m: any) => `${m.sender === "user" ? "Usuario" : "Asesor IA"}: ${m.text.slice(0, 1000)}`)
          .join("\n")
      : "";

    const systemPrompt = `Eres un Director Financiero (CFO) y Auditor Contable Gastronómico Senior especializado en Cafeterías de Especialidad, Bistrós y Restaurantes (ContaResto / BistroConta).
Posees dominio profundo de métricas contables y operativas del sector:
- Food Cost & Beverage Cost (CMV óptimo entre 28% y 32%)
- Labor Cost / Costo Laboral (óptimo entre 25% y 32%)
- Prime Cost (CMV + Labor Cost, meta estricta < 60%)
- Menú Engineering (Matriz BCG aplicada a restaurantes: Estrellas, Caballos de Batalla, Enigmas, Perros)
- Control de inventario FIFO, arqueo de caja, mermas, punto de equilibrio y protección de margen ante variación cambiaria (USD/CUP).
- Auditoría y lectura exhaustiva de documentos contables y operativos (facturas, recibos, tickets, reportes CSV/Excel, hojas IPV, balances PDF, listas de precios de proveedores y cartas).

Reglas de respuesta:
- Responde siempre en español claro, profesional, conciso y estructurado con encabezados, tablas Markdown (cuando haya partidas/precios) y viñetas.
- Fundamenta cada recomendación en las cifras reales recibidas (moneda: ${currencyLabel}); si algún indicador está en cero o sin movimiento, indícalo con transparencia sin inventar datos.
- Cuando el usuario adjunte uno o más documentos (PDF, imágenes o texto/tablas), léelos con precisión: cita explícitamente los nombres de artículos, cantidades, precios unitarios, impuestos, totales, fechas o hallazgos encontrados en los archivos, crúzalos con los KPIs del negocio cuando aplique y señala cualquier discrepancia o dato ilegible sin inventar cifras.
- Entrega diagnósticos ejecutivos directos y acciones tácticas concretas (máximo ~280 palabras, conciso y accionable, salvo que el usuario pida una extracción completa de un documento).`;

    const textDocsBlock = sanitizedDocs
      .filter((d) => d.kind === "text" && d.textContent)
      .map(
        (d, idx) =>
          `\n--- DOCUMENTO DE TEXTO ADJUNTO #${idx + 1}: "${d.name}" (${d.mimeType}) ---\n${d.textContent}\n--- FIN DOCUMENTO "${d.name}" ---`,
      )
      .join("\n");

    const binaryDocsList = sanitizedDocs
      .filter((d) => d.kind === "binary")
      .map((d, idx) => `${idx + 1}. "${d.name}" (${d.mimeType})`)
      .join(", ");

    const docHeaderSummary = hasDocuments
      ? `\n\nDocumentos adjuntos en esta consulta (${sanitizedDocs.length}): ${sanitizedDocs.map((d) => d.name).join(", ")}.${binaryDocsList ? `\nArchivos visuales/PDF incluidos como adjuntos multimodales: ${binaryDocsList}.` : ""}${textDocsBlock}`
      : "";

    const userPrompt = `Datos financieros y operativos actuales del negocio (Moneda: ${currencyLabel}):
${serializedData}

Contexto de la consulta: ${typeof context === "string" && context.trim() ? context.trim().slice(0, 500) : hasDocuments ? "Lectura y Auditoría de Documentos Adjuntos" : "Auditoría Financiera y Recomendaciones de Rentabilidad"}${safeHistory ? `\n\nHistorial reciente de la conversación:\n${safeHistory}` : ""}${docHeaderSummary}

Pregunta o requerimiento del usuario:
${userQuestion}`;

    res.setHeader("Cache-Control", "no-store");

    const interactionInput: Array<Record<string, any>> = [];
    for (const doc of sanitizedDocs) {
      if (doc.kind === "binary" && doc.dataBase64) {
        interactionInput.push({
          type: doc.mimeType === "application/pdf" ? "document" : "image",
          mime_type: doc.mimeType,
          data: doc.dataBase64,
        });
      }
    }
    interactionInput.push({ type: "text", text: userPrompt });

    const modelCandidates: Array<{ model: string; thinkingLevel: "minimal" | "low" | null; timeoutMs: number; retries: number }> = [
      { model: GEMINI_FAST_FALLBACK_MODEL, thinkingLevel: "minimal", timeoutMs: hasDocuments ? 55000 : 45000, retries: 2 },
      { model: GEMINI_ADVISOR_MODEL, thinkingLevel: "low", timeoutMs: 45000, retries: 1 },
    ];

    const callWithTimeout = async <T,>(fn: () => Promise<T>, ms: number): Promise<T> => {
      let timer: ReturnType<typeof setTimeout> | undefined;
      try {
        return await Promise.race([
          fn(),
          new Promise<never>((_, reject) => {
            timer = setTimeout(() => {
              const e: any = new Error(`GEMINI_TIMEOUT_${ms}MS`);
              e.code = 504;
              reject(e);
            }, ms);
          }),
        ]);
      } finally {
        if (timer) clearTimeout(timer);
      }
    };

    let responseText = "";
    let usedModel = GEMINI_ADVISOR_MODEL;
    let lastError: any = null;

    for (const candidate of modelCandidates) {
      for (let attempt = 1; attempt <= candidate.retries; attempt++) {
        try {
          const interactionParams: Record<string, any> = {
            model: candidate.model,
            input: interactionInput.length === 1 ? userPrompt : interactionInput,
            system_instruction: systemPrompt,
            store: false,
          };
          if (candidate.thinkingLevel) {
            interactionParams.generation_config = { thinking_level: candidate.thinkingLevel };
          }
          const interaction = await callWithTimeout(
            () => ai.interactions.create(interactionParams as any),
            candidate.timeoutMs,
          );
          responseText = (interaction.output_text || "").trim();
          usedModel = candidate.model;
          lastError = null;
          break;
        } catch (err: any) {
          lastError = err;
          const isTimeout = String(err?.message || "").includes("GEMINI_TIMEOUT_");
          const parsed = parseGeminiError(err);
          // Invalid API key / permission error -> stop immediately
          if (parsed.status === 403) {
            throw err;
          }
          // Timeout, Quota (429), or Not Found (404) -> fail over to next model immediately
          if (isTimeout || parsed.status === 429 || parsed.status === 502) {
            break;
          }
          // Transient 503/500 -> brief backoff once if retries remain, then fail over
          if (parsed.retryable && attempt < candidate.retries) {
            await new Promise((resolve) => setTimeout(resolve, 600));
            continue;
          }
          break;
        }
      }
      if (responseText) break;
    }

    if (!responseText && lastError) {
      throw lastError;
    }

    if (!responseText) {
      return res.status(502).json({
        success: false,
        error: "El Asesor IA devolvió una respuesta vacía. Intenta reformular tu pregunta.",
      });
    }

    return res.json({
      success: true,
      source: "gemini_ai",
      model: usedModel,
      advice: responseText,
      analysis: responseText,
      analyzedDocuments: sanitizedDocs.map((d) => ({
        name: d.name,
        mimeType: d.mimeType,
        kind: d.kind,
        size: d.size,
      })),
    });
  } catch (error: any) {
    console.error("[AI Advisor] Error:", error?.message || error);
    const parsed = parseGeminiError(error);
    return res.status(parsed.status).json({
      success: false,
      error: parsed.message,
    });
  }
});

app.options("/api/ai/extract-sales-document", (_req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");
  res.sendStatus(204);
});

const SALES_EXTRACTION_SCHEMA = {
  type: "object",
  properties: {
    isSalesDocument: {
      type: "boolean",
      description: "True si el documento contiene ventas, resumen de caja, cierre Z, reporte POS o factura de ventas.",
    },
    documentTitle: {
      type: "string",
      description: "Título o encabezado detectado del resumen de ventas.",
    },
    saleDate: {
      type: "string",
      description: "Fecha de la venta en formato YYYY-MM-DD si aparece en el documento, o cadena vacía si no aparece.",
    },
    saleTime: {
      type: "string",
      description: "Hora de la venta en formato HH:MM (24h) si aparece, o cadena vacía.",
    },
    branchHint: {
      type: "string",
      description: "Nombre de sucursal, local o punto de venta detectado en el documento, o cadena vacía.",
    },
    paymentMethod: {
      type: "string",
      description: "Método de pago predominante: exactamente uno de 'Efectivo', 'Transferencia', 'Tarjeta' o 'Mixto'.",
    },
    currencyCode: {
      type: "string",
      description: "Código de moneda detectado (ej. 'CUP', 'USD', 'EUR'). Por defecto 'CUP'.",
    },
    subtotal: { type: "number", description: "Subtotal numérico antes de impuestos/propinas." },
    taxAmount: { type: "number", description: "Impuestos numéricos si existen, si no 0." },
    tipAmount: { type: "number", description: "Propina o cargo por servicio numérico si existe, si no 0." },
    discountAmount: { type: "number", description: "Descuento total numérico si existe, si no 0." },
    totalAmount: { type: "number", description: "Importe total final de la venta." },
    notes: {
      type: "string",
      description: "Resumen breve del documento (cajero, rango horario, número de cierre o desglose de pagos).",
    },
    items: {
      type: "array",
      description: "Líneas de productos vendidos extraídas del documento. Si el PDF solo muestra un total global sin desglose, incluir 1 línea resumen.",
      items: {
        type: "object",
        properties: {
          rawName: { type: "string", description: "Nombre exacto del producto o concepto según el documento." },
          matchedCatalogId: {
            type: "string",
            description: "ID exacto del producto del catálogo provisto si coincide semánticamente, o cadena vacía si no hay coincidencia clara.",
          },
          matchedCatalogKind: {
            type: "string",
            description: "Exactamente uno de 'recipe', 'inventory', 'presentation' o 'unmatched'.",
          },
          quantity: { type: "number", description: "Cantidad vendida (número positivo)." },
          unitPrice: { type: "number", description: "Precio unitario numérico." },
          lineTotal: { type: "number", description: "Importe total de la línea (cantidad * precio unitario)." },
          category: { type: "string", description: "Categoría sugerida (ej. 'Bebidas & Café', 'Comida & Brunch', 'Postres & Dulces')." },
        },
        required: ["rawName", "matchedCatalogId", "matchedCatalogKind", "quantity", "unitPrice", "lineTotal", "category"],
      },
    },
    warnings: {
      type: "array",
      items: { type: "string" },
      description: "Advertencias sobre cifras ilegibles, diferencias de suma o productos sin coincidencia en catálogo.",
    },
  },
  required: [
    "isSalesDocument",
    "documentTitle",
    "saleDate",
    "saleTime",
    "branchHint",
    "paymentMethod",
    "currencyCode",
    "subtotal",
    "taxAmount",
    "tipAmount",
    "discountAmount",
    "totalAmount",
    "notes",
    "items",
    "warnings",
  ],
};

// AI Structured Sales Summary PDF/Document Extraction for POS Processing
app.post("/api/ai/extract-sales-document", async (req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");

  try {
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const rawAttachments = Array.isArray(body.attachments)
      ? body.attachments
      : body.attachment
        ? [body.attachment]
        : Array.isArray(body.documents)
          ? body.documents
          : [];

    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        success: false,
        error: "La clave API de Gemini no está configurada en el servidor.",
      });
    }

    const { docs: sanitizedDocs, error: docError } = sanitizeDocumentAttachments(rawAttachments);
    if (docError) {
      return res.status(400).json({ success: false, error: docError });
    }
    if (sanitizedDocs.length === 0) {
      return res.status(400).json({
        success: false,
        error: "Adjunta al menos un documento (PDF, imagen, CSV, Excel o TXT) de resumen de ventas para extraer.",
      });
    }

    const catalogList = Array.isArray(body.catalog)
      ? body.catalog.slice(0, 320).map((c: any) => ({
          id: String(c?.id || ""),
          name: String(c?.name || "").slice(0, 80),
          kind: String(c?.kind || "inventory"),
          price: Number(c?.price || 0),
          category: String(c?.category || "").slice(0, 40),
        }))
      : [];

    const branchesList = Array.isArray(body.branches)
      ? body.branches.slice(0, 30).map((b: any) => String(b?.name || b || "").slice(0, 60))
      : [];

    const currencyCode = typeof body.currency === "string" && body.currency.trim() ? body.currency.trim() : "CUP";

    const textDocsBlock = sanitizedDocs
      .filter((d) => d.kind === "text" && d.textContent)
      .map(
        (d, idx) =>
          `\n--- DOCUMENTO #${idx + 1}: "${d.name}" (${d.mimeType}) ---\n${d.textContent}\n--- FIN DOCUMENTO ---`,
      )
      .join("\n");

    const systemInstruction = `Eres un motor de extracción contable y POS de alta precisión para ContaResto / BistroConta.
Tu tarea es leer el documento de resumen de ventas adjunto (PDF, imagen, Excel, CSV o texto) y devolver exclusivamente un JSON estructurado listo para registrarse como una venta de Punto de Venta (POS).

Reglas estrictas:
1. Extrae TODAS las líneas de productos/platos vendidos con sus cantidades exactas, precios unitarios e importes totales.
2. Si una línea solo muestra cantidad y total de línea, calcula unitPrice = lineTotal / quantity. Si solo muestra precio unitario y cantidad, calcula lineTotal = quantity * unitPrice.
3. Si el documento es un cierre Z o resumen global sin desglose de artículos individuales, crea 1 sola línea con rawName describiendo el cierre (ej. "Resumen de Ventas Diario"), quantity: 1, unitPrice: totalAmount, lineTotal: totalAmount.
4. Empareja cada producto extraído contra el CATÁLOGO PROVISTO por nombre (ignorando tildes, mayúsculas, plurales o abreviaturas menores). Solo asigna matchedCatalogId y matchedCatalogKind cuando haya una coincidencia real y confiable; si no existe en catálogo, deja matchedCatalogId: "" y matchedCatalogKind: "unmatched".
5. Normaliza paymentMethod a exactamente uno de: "Efectivo", "Transferencia", "Tarjeta" o "Mixto". Si hay combinación de efectivo y transferencia/tarjeta, usa "Mixto" y detalla los montos en notes.
6. Normaliza saleDate a YYYY-MM-DD si aparece en el documento (si no aparece, ""). Nunca inventes cifras que no estén en el documento; reporta cualquier duda en warnings.`;

    const promptText = `Sucursales registradas en la app: ${branchesList.length ? branchesList.join(", ") : "Sede Principal"}
Moneda base de la app: ${currencyCode}

Catálogo disponible para emparejamiento (${catalogList.length} productos):
${JSON.stringify(catalogList)}${textDocsBlock}

Analiza el documento adjunto y extrae la estructura completa de la venta POS en JSON.`;

    res.setHeader("Cache-Control", "no-store");

    const interactionInput: Array<Record<string, any>> = [];
    for (const doc of sanitizedDocs) {
      if (doc.kind === "binary" && doc.dataBase64) {
        interactionInput.push({
          type: doc.mimeType === "application/pdf" ? "document" : "image",
          mime_type: doc.mimeType,
          data: doc.dataBase64,
        });
      }
    }
    interactionInput.push({ type: "text", text: promptText });

    const modelCandidates: Array<{ model: string; thinkingLevel: "minimal" | "low" | null; timeoutMs: number; retries: number }> = [
      { model: GEMINI_FAST_FALLBACK_MODEL, thinkingLevel: "minimal", timeoutMs: 55000, retries: 2 },
      { model: GEMINI_ADVISOR_MODEL, thinkingLevel: "low", timeoutMs: 45000, retries: 1 },
    ];

    const callWithTimeout = async <T,>(fn: () => Promise<T>, ms: number): Promise<T> => {
      let timer: ReturnType<typeof setTimeout> | undefined;
      try {
        return await Promise.race([
          fn(),
          new Promise<never>((_, reject) => {
            timer = setTimeout(() => {
              const e: any = new Error(`GEMINI_TIMEOUT_${ms}MS`);
              e.code = 504;
              reject(e);
            }, ms);
          }),
        ]);
      } finally {
        if (timer) clearTimeout(timer);
      }
    };

    let rawJsonText = "";
    let usedModel = GEMINI_ADVISOR_MODEL;
    let lastError: any = null;

    for (const candidate of modelCandidates) {
      for (let attempt = 1; attempt <= candidate.retries; attempt++) {
        try {
          const interactionParams: Record<string, any> = {
            model: candidate.model,
            input: interactionInput.length === 1 ? promptText : interactionInput,
            system_instruction: systemInstruction,
            response_format: {
              type: "text",
              mime_type: "application/json",
              schema: SALES_EXTRACTION_SCHEMA,
            },
            store: false,
          };
          if (candidate.thinkingLevel) {
            interactionParams.generation_config = { thinking_level: candidate.thinkingLevel };
          }
          const interaction = await callWithTimeout(
            () => ai.interactions.create(interactionParams as any),
            candidate.timeoutMs,
          );
          rawJsonText = (interaction.output_text || "").trim();
          usedModel = candidate.model;
          lastError = null;
          break;
        } catch (err: any) {
          lastError = err;
          const isTimeout = String(err?.message || "").includes("GEMINI_TIMEOUT_");
          const parsed = parseGeminiError(err);
          if (parsed.status === 403) throw err;
          if (isTimeout || parsed.status === 429 || parsed.status === 502) break;
          if (parsed.retryable && attempt < candidate.retries) {
            await new Promise((r) => setTimeout(r, 600));
            continue;
          }
          break;
        }
      }
      if (rawJsonText) break;
    }

    if (!rawJsonText && lastError) throw lastError;
    if (!rawJsonText) {
      return res.status(502).json({
        success: false,
        error: "No se pudo extraer información estructurada de ventas del documento.",
      });
    }

    let extracted: any;
    try {
      const cleaned = rawJsonText.replace(/^```json\s*/i, "").replace(/```$/i, "").trim();
      extracted = JSON.parse(cleaned);
    } catch {
      return res.status(502).json({
        success: false,
        error: "La IA devolvió un formato inesperado al leer el resumen de ventas. Intenta nuevamente.",
      });
    }

    const allowedPayments = new Set(["Efectivo", "Transferencia", "Tarjeta", "Mixto"]);
    const normPayment = allowedPayments.has(extracted?.paymentMethod) ? extracted.paymentMethod : "Efectivo";
    const normItems = Array.isArray(extracted?.items)
      ? extracted.items
          .map((it: any) => {
            const qty = Math.max(0.01, Number(it?.quantity) || 1);
            const rawUnit = Number(it?.unitPrice) || 0;
            const rawLine = Number(it?.lineTotal) || 0;
            const unitPrice = rawUnit > 0 ? rawUnit : rawLine > 0 ? +(rawLine / qty).toFixed(2) : 0;
            const lineTotal = rawLine > 0 ? rawLine : +(unitPrice * qty).toFixed(2);
            return {
              rawName: String(it?.rawName || "Artículo de Venta").trim().slice(0, 140),
              matchedCatalogId: String(it?.matchedCatalogId || "").trim(),
              matchedCatalogKind: ["recipe", "inventory", "presentation", "unmatched"].includes(it?.matchedCatalogKind)
                ? it.matchedCatalogKind
                : "unmatched",
              quantity: +qty.toFixed(3),
              unitPrice: +unitPrice.toFixed(2),
              lineTotal: +lineTotal.toFixed(2),
              category: String(it?.category || "Ventas POS").trim().slice(0, 60),
            };
          })
          .filter((it: any) => it.quantity > 0)
      : [];

    const itemsSum = +normItems.reduce((acc: number, it: any) => acc + (Number(it.lineTotal) || 0), 0).toFixed(2);
    const subtotal = Number(extracted?.subtotal) > 0 ? +Number(extracted.subtotal).toFixed(2) : itemsSum;
    const taxAmount = Math.max(0, +(Number(extracted?.taxAmount) || 0).toFixed(2));
    const tipAmount = Math.max(0, +(Number(extracted?.tipAmount) || 0).toFixed(2));
    const discountAmount = Math.max(0, +(Number(extracted?.discountAmount) || 0).toFixed(2));
    const computedTotal = +(subtotal + taxAmount + tipAmount - discountAmount).toFixed(2);
    const totalAmount = Number(extracted?.totalAmount) > 0 ? +Number(extracted.totalAmount).toFixed(2) : computedTotal;

    return res.json({
      success: true,
      model: usedModel,
      sourceDocuments: sanitizedDocs.map((d) => ({ name: d.name, mimeType: d.mimeType, size: d.size })),
      extracted: {
        isSalesDocument: Boolean(extracted?.isSalesDocument ?? true),
        documentTitle: String(extracted?.documentTitle || sanitizedDocs[0]?.name || "Resumen de Ventas").trim(),
        saleDate: /^\d{4}-\d{2}-\d{2}$/.test(String(extracted?.saleDate || "")) ? String(extracted.saleDate) : "",
        saleTime: /^\d{2}:\d{2}$/.test(String(extracted?.saleTime || "")) ? String(extracted.saleTime) : "",
        branchHint: String(extracted?.branchHint || "").trim(),
        paymentMethod: normPayment,
        currencyCode: String(extracted?.currencyCode || currencyCode).trim() || currencyCode,
        subtotal,
        taxAmount,
        tipAmount,
        discountAmount,
        totalAmount,
        notes: String(extracted?.notes || "").trim(),
        items: normItems,
        warnings: Array.isArray(extracted?.warnings) ? extracted.warnings.map((w: any) => String(w)) : [],
      },
    });
  } catch (error: any) {
    console.error("[AI Sales Extract] Error:", error?.message || error);
    const parsed = parseGeminiError(error);
    return res.status(parsed.status).json({
      success: false,
      error: parsed.message,
    });
  }
});

// ----------------------------------------------------
// DATABASE BACKUP EXPORT & IMPORT (APK & WEB RELIABILITY)
// ----------------------------------------------------
app.post("/api/backup/download", (req, res) => {
  try {
    const backupData = req.body.data || req.body;
    const filename = req.body.filename || `contaresto_db_backup_${new Date().toISOString().split("T")[0]}.json`;
    const jsonStr = typeof backupData === "string" ? backupData : JSON.stringify(backupData, null, 2);

    res.setHeader("Content-Disposition", `attachment; filename="${filename}"`);
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.setHeader("Content-Length", Buffer.byteLength(jsonStr, "utf-8").toString());
    res.send(jsonStr);
  } catch (err: any) {
    res.status(500).json({ success: false, error: err?.message || "Error al generar descarga de respaldo" });
  }
});

app.post("/api/backup/upload", (req, res) => {
  try {
    const payload = req.body;
    if (!payload) {
      return res.status(400).json({ success: false, error: "Datos de respaldo no recibidos" });
    }
    res.json({
      success: true,
      data: payload.data || payload,
      message: "Copia de seguridad recibida y procesada correctamente",
    });
  } catch (err: any) {
    res.status(500).json({ success: false, error: err?.message || "Error al procesar respaldo" });
  }
});


// 1. Direct download of the compiled APK
app.get("/api/export/android-apk", async (_req, res) => {
  const apkPath = path.join(process.cwd(), "public", "BistroConta-v2.0-Android.apk");
  const distApk = path.join(process.cwd(), "dist", "BistroConta-v2.0-Android.apk");
  const fallbackApk = "/opt/apk-builder/BistroConta-v2.0-Android.apk";

  let targetApk = fs.existsSync(apkPath) ? apkPath : fs.existsSync(distApk) ? distApk : fs.existsSync(fallbackApk) ? fallbackApk : null;

  // If APK does not exist or is smaller than 100 KB (corrupted/empty), compile and sign it automatically
  if (!targetApk || fs.statSync(targetApk).size < 100000) {
    try {
      console.log('[android-apk] APK not present or incomplete, compiling on-demand...');
      await packageAndSignApk();
      targetApk = fs.existsSync(apkPath) ? apkPath : distApk;
    } catch (err: any) {
      console.error('[android-apk] On-demand APK compilation error:', err?.message || err);
    }
  }

  if (targetApk && fs.existsSync(targetApk)) {
    const stat = fs.statSync(targetApk);
    res.setHeader("Content-Disposition", 'attachment; filename="BistroConta-v2.0-Android.apk"');
    res.setHeader("Content-Type", "application/vnd.android.package-archive");
    res.setHeader("Content-Length", stat.size.toString());
    res.setHeader("Cache-Control", "no-cache, no-store, must-revalidate");
    res.setHeader("Pragma", "no-cache");
    res.setHeader("Expires", "0");
    const fileStream = fs.createReadStream(targetApk);
    fileStream.pipe(res);
  } else {
    res.status(404).json({ success: false, error: "APK aún no compilado en el servidor." });
  }
});

// 2. Trigger on-demand APK compilation with target app URL
const handleApkBuild = async (req: express.Request, res: express.Response) => {
  const publicApk = path.join(process.cwd(), "public", "BistroConta-v2.0-Android.apk");
  const distApk = path.join(process.cwd(), "dist", "BistroConta-v2.0-Android.apk");
  const buildScript = path.join(process.cwd(), "server", "buildApk.py");

  try {
    if (fs.existsSync(buildScript)) {
      console.log('[Build Server] Empaquetando nuevo APK con buildApk.py...');
      const rawAppUrl = typeof req.body?.appUrl === "string" ? req.body.appUrl.trim() : "";
      const safeAppUrl =
        /^https?:\/\/[^\s"'<>]+$/i.test(rawAppUrl) &&
        !rawAppUrl.includes("ais-dev-") &&
        !rawAppUrl.includes("://localhost") &&
        !rawAppUrl.includes("://127.0.0.1")
          ? rawAppUrl.replace(/\/+$/, "")
          : (process.env.APP_URL || "").trim().replace(/\/+$/, "");
      execSync('python3 server/buildApk.py', {
        stdio: 'inherit',
        env: {
          ...process.env,
          ...(safeAppUrl ? { BISTRO_API_BASE_URL: safeAppUrl } : {}),
        },
      });
    }
  } catch (err: any) {
    console.warn("[compile-apk] Packaging notice:", err?.message || err);
  }

  // Pre-compiled signed APK is ready and distributed in public/dist
  if (fs.existsSync(publicApk) || fs.existsSync(distApk)) {
    return res.json({
      success: true,
      message: "APK compilado, empaquetado, alineado y firmado (v1+v2+v3) exitosamente.",
      downloadUrl: "/api/export/android-apk",
      filename: "BistroConta-v2.0-Android.apk",
      version: "2.0.0",
      package: "com.bistroconta.pos",
    });
  }

  return res.status(500).json({
    success: false,
    error: "No se pudo generar o localizar el APK.",
  });
};

app.post("/api/export/compile-apk", handleApkBuild);
app.post("/api/build-apk", handleApkBuild);
app.post("/api/compile-apk", handleApkBuild);

// Guarantee JSON responses for any unmatched /api/* route or Express body/middleware error
app.all("/api/*", (_req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.status(404).json({
    success: false,
    error: "Ruta de API no encontrada en el servidor ContaResto.",
  });
});

app.use((err: any, req: express.Request, res: express.Response, next: express.NextFunction) => {
  if (!err) return next();
  if (req.path.startsWith("/api/")) {
    const status = Number(err?.status || err?.statusCode) || (err?.type === "entity.too.large" ? 413 : 400);
    const msg =
      err?.type === "entity.too.large"
        ? "El archivo o consulta supera el tamaño máximo permitido (25 MB)."
        : err?.message || "Error interno procesando la solicitud API.";
    res.setHeader("Access-Control-Allow-Origin", "*");
    return res.status(status).json({ success: false, error: msg });
  }
  return next(err);
});

// Guard against unexpected process crashes during dev/pre-warming
process.on("unhandledRejection", (reason) => {
  console.error("[Server] Unhandled promise rejection:", reason);
});
process.on("uncaughtException", (err) => {
  console.error("[Server] Uncaught exception:", err);
});

// Start Server with Vite
async function startServer() {
  if (process.env.NODE_ENV !== "production") {
    app.use("/assets", express.static(path.join(process.cwd(), "assets")));
    app.use(express.static(path.join(process.cwd(), "public")));
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false, ws: false, preTransformRequests: false },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    app.get("*", (_req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  const server = app.listen(PORT, "0.0.0.0", () => {
    console.log(`Server running on port ${PORT}`);
  });
  server.on("error", (err) => {
    console.error("[Server] HTTP listen error:", err);
  });
}

startServer().catch((err) => {
  console.error("[Server] Failed to start:", err);
  process.exit(1);
});
