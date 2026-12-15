// Supabase Edge Function: financial-advisor
// Deploy with: supabase functions deploy financial-advisor --no-verify-jwt
// Secret required: supabase secrets set GEMINI_API_KEY=<your-key>

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization, apikey, x-client-info",
};

// Primary model with automatic failover to gemini-3.1-flash-lite on 503 (high demand) or 429 (quota)
const MODEL_CANDIDATES = [
  { model: "gemini-4-hydrogen", thinkingLevel: "LOW" },
  { model: "gemini-3.1-flash-lite", thinkingLevel: null },
] as const;

const ALLOWED_BINARY_DOC_MIMES = new Set([
  "application/pdf",
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/gif",
]);
const MAX_DOC_ATTACHMENTS = 4;
const MAX_SINGLE_BINARY_BYTES = 8 * 1024 * 1024;
const MAX_TOTAL_BINARY_BYTES = 12 * 1024 * 1024;
const MAX_SINGLE_TEXT_CHARS = 30000;
const MAX_TOTAL_TEXT_CHARS = 50000;

interface SanitizedEdgeDoc {
  name: string;
  mimeType: string;
  kind: "binary" | "text";
  size: number;
  dataBase64?: string;
  textContent?: string;
}

function sanitizeEdgeAttachments(raw: unknown): { docs: SanitizedEdgeDoc[]; error?: string } {
  if (!Array.isArray(raw) || raw.length === 0) return { docs: [] };
  if (raw.length > MAX_DOC_ATTACHMENTS) {
    return { docs: [], error: `Puedes adjuntar un máximo de ${MAX_DOC_ATTACHMENTS} documentos por consulta.` };
  }
  const docs: SanitizedEdgeDoc[] = [];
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
        return { docs: [], error: `El archivo "${name}" supera el límite de 8 MB permitido.` };
      }
      totalBinaryBytes += approxBytes;
      if (totalBinaryBytes > MAX_TOTAL_BINARY_BYTES) {
        return { docs: [], error: "El tamaño total de los documentos supera el límite de 12 MB por consulta." };
      }
      docs.push({ name, mimeType, kind: "binary", size: Number(rec.size) || approxBytes, dataBase64: cleanedB64 });
    } else if (rawText && rawText.trim().length > 0) {
      const remaining = Math.max(0, MAX_TOTAL_TEXT_CHARS - totalTextChars);
      if (remaining <= 0) continue;
      const sliced = rawText.slice(0, Math.min(MAX_SINGLE_TEXT_CHARS, remaining));
      totalTextChars += sliced.length;
      docs.push({ name, mimeType: mimeType || "text/plain", kind: "text", size: Number(rec.size) || sliced.length, textContent: sliced });
    } else if (rawBase64 && !ALLOWED_BINARY_DOC_MIMES.has(mimeType)) {
      return { docs: [], error: `El formato de "${name}" (${mimeType}) no está soportado.` };
    }
  }
  return { docs };
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS_HEADERS });
  }

  if (req.method !== "POST") {
    return new Response(
      JSON.stringify({ success: false, error: "Método no permitido. Usa POST." }),
      { status: 405, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
    );
  }

  try {
    const apiKey = Deno.env.get("GEMINI_API_KEY");
    if (!apiKey) {
      return new Response(
        JSON.stringify({
          success: false,
          error: "Falta configurar el secreto GEMINI_API_KEY en Supabase Edge Functions.",
        }),
        { status: 503, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
      );
    }

    const body = await req.json().catch(() => ({}));
    const {
      action,
      question,
      query,
      financialContext,
      financialData,
      context,
      currency,
      currencySymbol,
      history,
      attachments,
      attachment,
      documents,
      catalog,
      branches,
    } = body || {};

    const rawDocsInput = Array.isArray(attachments)
      ? attachments
      : attachment
        ? [attachment]
        : documents;

    const { docs: sanitizedDocs, error: docValidationError } = sanitizeEdgeAttachments(
      rawDocsInput,
    );
    if (docValidationError) {
      return new Response(
        JSON.stringify({ success: false, error: docValidationError }),
        { status: 400, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
      );
    }

    if (action === "extract_sales_document") {
      if (sanitizedDocs.length === 0) {
        return new Response(
          JSON.stringify({ success: false, error: "Adjunta al menos un documento de resumen de ventas." }),
          { status: 400, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
        );
      }

      const catalogList = Array.isArray(catalog)
        ? catalog.slice(0, 320).map((c: any) => ({
            id: String(c?.id || ""),
            name: String(c?.name || "").slice(0, 80),
            kind: String(c?.kind || "inventory"),
            price: Number(c?.price || 0),
            category: String(c?.category || "").slice(0, 40),
          }))
        : [];
      const branchesList = Array.isArray(branches)
        ? branches.slice(0, 30).map((b: any) => String(b?.name || b || "").slice(0, 60))
        : [];
      const curCode = typeof currency === "string" && currency.trim() ? currency.trim() : "CUP";

      const textBlock = sanitizedDocs
        .filter((d) => d.kind === "text" && d.textContent)
        .map((d, idx) => `\n--- DOCUMENTO #${idx + 1}: "${d.name}" (${d.mimeType}) ---\n${d.textContent}\n--- FIN ---`)
        .join("\n");

      const extractSys = `Eres un motor de extracción contable y POS de alta precisión para ContaResto / BistroConta. Lee el resumen de ventas adjunto y devuelve ÚNICAMENTE un objeto JSON válido con estas claves exactas: isSalesDocument (boolean), documentTitle (string), saleDate (YYYY-MM-DD o ""), saleTime (HH:MM o ""), branchHint (string), paymentMethod ("Efectivo"|"Transferencia"|"Tarjeta"|"Mixto"), currencyCode (string), subtotal (number), taxAmount (number), tipAmount (number), discountAmount (number), totalAmount (number), notes (string), items (array de {rawName, matchedCatalogId, matchedCatalogKind: "recipe"|"inventory"|"presentation"|"unmatched", quantity, unitPrice, lineTotal, category}), warnings (array de strings). Empareja cada línea contra el catálogo provisto solo si coincide con certeza.`;

      const extractPrompt = `Sucursales: ${branchesList.join(", ") || "Sede Principal"}\nMoneda: ${curCode}\nCatálogo (${catalogList.length}):\n${JSON.stringify(catalogList)}${textBlock}\n\nExtrae la venta POS en JSON.`;

      const extractParts: Array<Record<string, unknown>> = [];
      for (const d of sanitizedDocs) {
        if (d.kind === "binary" && d.dataBase64) {
          extractParts.push({ inline_data: { mime_type: d.mimeType, data: d.dataBase64 } });
        }
      }
      extractParts.push({ text: extractPrompt });

      for (const candidate of MODEL_CANDIDATES) {
        const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${candidate.model}:generateContent`;
        const genCfg: Record<string, unknown> = { responseMimeType: "application/json" };
        if (candidate.thinkingLevel) genCfg.thinkingConfig = { thinkingLevel: candidate.thinkingLevel };
        const ac = new AbortController();
        const timer = setTimeout(() => ac.abort(), 65000);
        try {
          const resp = await fetch(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json", "x-goog-api-key": apiKey, "User-Agent": "aistudio-build" },
            body: JSON.stringify({
              systemInstruction: { parts: [{ text: extractSys }] },
              contents: [{ role: "user", parts: extractParts }],
              generationConfig: genCfg,
            }),
            signal: ac.signal,
          });
          clearTimeout(timer);
          if (!resp.ok) {
            if (resp.status === 401 || resp.status === 403) {
              return new Response(JSON.stringify({ success: false, error: "Clave GEMINI_API_KEY inválida en Supabase." }), { status: 403, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } });
            }
            continue;
          }
          const gj = await resp.json().catch(() => null);
          const txt = (gj?.candidates?.[0]?.content?.parts || [])
            .filter((p: any) => typeof p?.text === "string" && !p?.thought)
            .map((p: any) => p.text)
            .join("")
            .trim();
          if (!txt) continue;
          const cleaned = txt.replace(/^```json\s*/i, "").replace(/```$/i, "").trim();
          const parsedObj = JSON.parse(cleaned);
          const allowedPay = new Set(["Efectivo", "Transferencia", "Tarjeta", "Mixto"]);
          const normItems = Array.isArray(parsedObj?.items)
            ? parsedObj.items.map((it: any) => {
                const qty = Math.max(0.01, Number(it?.quantity) || 1);
                const ru = Number(it?.unitPrice) || 0;
                const rl = Number(it?.lineTotal) || 0;
                const up = ru > 0 ? ru : rl > 0 ? +(rl / qty).toFixed(2) : 0;
                const lt = rl > 0 ? rl : +(up * qty).toFixed(2);
                return {
                  rawName: String(it?.rawName || "Artículo de Venta").trim().slice(0, 140),
                  matchedCatalogId: String(it?.matchedCatalogId || "").trim(),
                  matchedCatalogKind: ["recipe", "inventory", "presentation", "unmatched"].includes(it?.matchedCatalogKind) ? it.matchedCatalogKind : "unmatched",
                  quantity: +qty.toFixed(3),
                  unitPrice: +up.toFixed(2),
                  lineTotal: +lt.toFixed(2),
                  category: String(it?.category || "Ventas POS").trim().slice(0, 60),
                };
              })
            : [];
          const itemsSum = +normItems.reduce((a: number, it: any) => a + (Number(it.lineTotal) || 0), 0).toFixed(2);
          const subtotal = Number(parsedObj?.subtotal) > 0 ? +Number(parsedObj.subtotal).toFixed(2) : itemsSum;
          const taxAmount = Math.max(0, +(Number(parsedObj?.taxAmount) || 0).toFixed(2));
          const tipAmount = Math.max(0, +(Number(parsedObj?.tipAmount) || 0).toFixed(2));
          const discountAmount = Math.max(0, +(Number(parsedObj?.discountAmount) || 0).toFixed(2));
          const totalAmount = Number(parsedObj?.totalAmount) > 0 ? +Number(parsedObj.totalAmount).toFixed(2) : +(subtotal + taxAmount + tipAmount - discountAmount).toFixed(2);

          return new Response(
            JSON.stringify({
              success: true,
              model: candidate.model,
              sourceDocuments: sanitizedDocs.map((d) => ({ name: d.name, mimeType: d.mimeType, size: d.size })),
              extracted: {
                isSalesDocument: Boolean(parsedObj?.isSalesDocument ?? true),
                documentTitle: String(parsedObj?.documentTitle || sanitizedDocs[0]?.name || "Resumen de Ventas").trim(),
                saleDate: /^\d{4}-\d{2}-\d{2}$/.test(String(parsedObj?.saleDate || "")) ? String(parsedObj.saleDate) : "",
                saleTime: /^\d{2}:\d{2}$/.test(String(parsedObj?.saleTime || "")) ? String(parsedObj.saleTime) : "",
                branchHint: String(parsedObj?.branchHint || "").trim(),
                paymentMethod: allowedPay.has(parsedObj?.paymentMethod) ? parsedObj.paymentMethod : "Efectivo",
                currencyCode: String(parsedObj?.currencyCode || curCode).trim() || curCode,
                subtotal,
                taxAmount,
                tipAmount,
                discountAmount,
                totalAmount,
                notes: String(parsedObj?.notes || "").trim(),
                items: normItems,
                warnings: Array.isArray(parsedObj?.warnings) ? parsedObj.warnings.map((w: any) => String(w)) : [],
              },
            }),
            { status: 200, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
          );
        } catch {
          clearTimeout(timer);
          continue;
        }
      }
      return new Response(
        JSON.stringify({ success: false, error: "No se pudo extraer la venta del documento. Intenta nuevamente." }),
        { status: 502, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
      );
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

    const effectiveData = financialContext ?? financialData ?? {};
    const serializedData = JSON.stringify(effectiveData).slice(0, 10000);
    const currencyLabel =
      typeof currency === "string" && currency.trim()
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
- Entrega diagnósticos ejecutivos directos y acciones tácticas concretas (máximo ~550 palabras salvo que el usuario pida una extracción completa).`;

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

    const userParts: Array<Record<string, unknown>> = [];
    for (const doc of sanitizedDocs) {
      if (doc.kind === "binary" && doc.dataBase64) {
        userParts.push({
          inline_data: {
            mime_type: doc.mimeType,
            data: doc.dataBase64,
          },
        });
      }
    }
    userParts.push({ text: userPrompt });

    let lastStatus = 502;
    let lastErrorMessage = "No se pudo completar la consulta con Gemini.";

    for (const candidate of MODEL_CANDIDATES) {
      const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${candidate.model}:generateContent`;
      const reqPayload: Record<string, unknown> = {
        systemInstruction: { parts: [{ text: systemPrompt }] },
        contents: [{ role: "user", parts: userParts }],
      };
      if (candidate.thinkingLevel) {
        reqPayload.generationConfig = {
          thinkingConfig: { thinkingLevel: candidate.thinkingLevel },
        };
      }

      // Up to 2 quick attempts per model on transient 503 spikes; instant failover on timeout
      for (let attempt = 1; attempt <= 2; attempt++) {
        const ac = new AbortController();
        const timer = setTimeout(() => ac.abort(), hasDocuments ? 65000 : 45000);
        let geminiResp: Response;
        try {
          geminiResp = await fetch(endpoint, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "x-goog-api-key": apiKey,
              "User-Agent": "aistudio-build",
            },
            body: JSON.stringify(reqPayload),
            signal: ac.signal,
          });
        } catch (fetchErr: any) {
          clearTimeout(timer);
          if (fetchErr?.name === "AbortError") {
            lastStatus = 504;
            lastErrorMessage = "El modelo primario tardó demasiado en responder.";
            break; // immediately fail over to next model
          }
          lastStatus = 503;
          lastErrorMessage = fetchErr?.message || "Error de conexión con Gemini.";
          if (attempt < 2) {
            await new Promise((r) => setTimeout(r, 800));
            continue;
          }
          break;
        }
        clearTimeout(timer);

        const geminiJson = await geminiResp.json().catch(() => null);

        if (geminiResp.ok) {
          const parts = geminiJson?.candidates?.[0]?.content?.parts || [];
          const text = parts
            .filter((p: any) => typeof p?.text === "string" && !p?.thought)
            .map((p: any) => p.text)
            .join("")
            .trim();

          if (text) {
            return new Response(
              JSON.stringify({
                success: true,
                source: "supabase_edge_gemini",
                model: candidate.model,
                advice: text,
                analysis: text,
                analyzedDocuments: sanitizedDocs.map((d) => ({
                  name: d.name,
                  mimeType: d.mimeType,
                  kind: d.kind,
                  size: d.size,
                })),
              }),
              { status: 200, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
            );
          }
          lastStatus = 502;
          lastErrorMessage = "El Asesor IA devolvió una respuesta vacía.";
          break;
        }

        lastStatus = geminiResp.status;
        lastErrorMessage = geminiJson?.error?.message || `Error del proveedor IA (${geminiResp.status})`;

        // Invalid key / permission denied -> stop immediately
        if (geminiResp.status === 400 || geminiResp.status === 401 || geminiResp.status === 403) {
          return new Response(
            JSON.stringify({
              success: false,
              error: "La clave GEMINI_API_KEY en Supabase no es válida o no tiene permisos. Verifica tu clave en Google AI Studio.",
            }),
            { status: 403, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
          );
        }

        // Quota exceeded (429) or model not found (404) -> immediately fail over to next model
        if (geminiResp.status === 429 || geminiResp.status === 404) {
          break;
        }

        // High demand / transient 503/500 -> brief backoff once, then fail over to next model
        if ((geminiResp.status === 503 || geminiResp.status === 500) && attempt < 2) {
          await new Promise((r) => setTimeout(r, 900));
          continue;
        }
        break;
      }
    }

    const friendlyError =
      lastStatus === 429
        ? "Se alcanzó el límite diario gratuito de consultas en tu clave de Google AI Studio. Puedes habilitar facturación en Google AI Studio (aistudio.google.com/apikey) para ampliar la cuota o intentar más tarde."
        : lastStatus === 503
          ? "Los servidores de Gemini están experimentando alta demanda momentánea. Intenta nuevamente en unos segundos."
          : lastErrorMessage;

    return new Response(
      JSON.stringify({ success: false, error: friendlyError }),
      { status: lastStatus === 429 ? 429 : 503, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
    );
  } catch (err: any) {
    return new Response(
      JSON.stringify({
        success: false,
        error: err?.message || "Error interno al procesar la consulta con IA.",
      }),
      { status: 500, headers: { ...CORS_HEADERS, "Content-Type": "application/json" } },
    );
  }
});
