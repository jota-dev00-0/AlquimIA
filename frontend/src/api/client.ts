import { ptBR } from "../i18n/pt-BR";
import { createSSEParser, type SSEEvent } from "./sse";

const API_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

export const TOKEN_KEY = "agent.token";
export const LAST_CONVERSATION_KEY = "agent.lastConversation";
export const PROVIDER_KEY = "agent.provider";
export const MODEL_KEY = "agent.model";

export type ProviderId = "google" | "groq";

export interface ModelOption {
  id: string;
  label: string;
}

export interface ProviderOption {
  id: ProviderId;
  label: string;
  models: ModelOption[];
}

export interface ModelsResponse {
  default: { provider: ProviderId; model: string };
  providers: ProviderOption[];
}

export const DEFAULT_MODEL_SELECTION: { provider: ProviderId; model: string } = {
  provider: "google",
  model: "gemini-3.6-flash",
};

export const FALLBACK_MODELS: ModelsResponse = {
  default: { ...DEFAULT_MODEL_SELECTION },
  providers: [
    {
      id: "google",
      label: "Google",
      models: [
        { id: "gemini-3.6-flash", label: "Gemini 3.6 Flash" },
        { id: "gemini-3.5-flash-lite", label: "Gemini 3.5 Flash Lite" },
        { id: "gemini-3.1-flash-lite", label: "Gemini 3.1 Flash Lite" },
      ],
    },
    {
      id: "groq",
      label: "Groq",
      models: [
        { id: "openai/gpt-oss-20b", label: "GPT-OSS 20B" },
        { id: "openai/gpt-oss-120b", label: "GPT-OSS 120B" },
      ],
    },
  ],
};

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface Source {
  title: string;
  url: string;
}

export interface Message {
  id: string;
  role: string;
  content: string;
  sources?: Source[] | null;
  created_at: string;
  actions?: import("../components/ActionCard").PendingAction[];
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export function getLastConversation(): string | null {
  try {
    return window.localStorage.getItem(LAST_CONVERSATION_KEY);
  } catch {
    return null;
  }
}

export function setLastConversation(id: string): void {
  window.localStorage.setItem(LAST_CONVERSATION_KEY, id);
}

export function clearLastConversation(): void {
  window.localStorage.removeItem(LAST_CONVERSATION_KEY);
}

export function getStoredModelSelection(): { provider: ProviderId; model: string } {
  try {
    const provider = window.localStorage.getItem(PROVIDER_KEY) as ProviderId | null;
    const model = window.localStorage.getItem(MODEL_KEY);
    if (provider && model) {
      return { provider, model };
    }
  } catch {
    // ignore storage errors
  }
  return { ...DEFAULT_MODEL_SELECTION };
}

export function setStoredModelSelection(provider: ProviderId, model: string): void {
  try {
    window.localStorage.setItem(PROVIDER_KEY, provider);
    window.localStorage.setItem(MODEL_KEY, model);
  } catch {
    // ignore storage errors
  }
}

export function errorMessageForCode(code: string): string {
  switch (code) {
    case "notion_not_configured":
      return ptBR.error.notion_not_configured;
    case "invalid_proposal":
      return ptBR.error.invalid_proposal;
    case "unauthorized":
      return ptBR.error.tokenInvalid;
    case "model_rate_limited":
      return ptBR.error.model_rate_limited;
    case "timeout":
      return ptBR.error.timeout;
    case "network":
      return ptBR.error.network;
    case "model_not_found":
      return ptBR.error.model_not_found;
    case "provider_not_configured":
      return ptBR.error.provider_not_configured;
    case "model_unavailable":
      return ptBR.error.model_unavailable;
    case "invalid_model":
      return ptBR.error.invalid_model;
    default:
      return ptBR.error.internal;
  }
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function toApiError(response: Response): Promise<ApiError> {
  let code = "internal";
  let message = ptBR.error.internal;
  try {
    const body = await response.json();
    const error = body?.error;
    if (error && typeof error.code === "string") {
      code = error.code;
    }
    if (error && typeof error.message === "string") {
      message = error.message;
    }
  } catch {
    // Non-JSON error body: keep the generic internal error.
  }
  if (response.status === 401) {
    clearToken();
  }
  return new ApiError(response.status, code, message);
}

export async function apiFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { ...authHeaders(), ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "network", ptBR.error.network);
  }
  if (!response.ok) {
    throw await toApiError(response);
  }
  return response;
}

export async function listConversations(): Promise<Conversation[]> {
  const response = await apiFetch("/api/conversations");
  return (await response.json()) as Conversation[];
}

export async function listMessages(conversationId: string): Promise<Message[]> {
  const response = await apiFetch(
    `/api/conversations/${encodeURIComponent(conversationId)}/messages`,
  );
  return (await response.json()) as Message[];
}

export async function listModels(): Promise<ModelsResponse> {
  try {
    const response = await apiFetch("/api/models");
    const body = (await response.json()) as ModelsResponse;
    if (!body?.default || !Array.isArray(body.providers)) {
      return FALLBACK_MODELS;
    }
    return body;
  } catch {
    return FALLBACK_MODELS;
  }
}

export async function checkHealth(): Promise<void> {
  await fetch(`${API_URL}/api/health`, { cache: "no-store" });
}

export interface ChatStreamHandlers {
  onEvent: (event: SSEEvent) => void;
  onFirstByte?: () => void;
  signal?: AbortSignal;
}

export interface ChatSelection {
  provider: ProviderId;
  model: string;
}

export async function streamChat(
  conversationId: string | null,
  message: string,
  handlers: ChatStreamHandlers,
  selection: ChatSelection = DEFAULT_MODEL_SELECTION,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/chat`, {
      method: "POST",
      headers: {
        ...authHeaders(),
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({
        conversation_id: conversationId,
        message,
        provider: selection.provider,
        model: selection.model,
      }),
      signal: handlers.signal,
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") {
      throw error;
    }
    throw new ApiError(0, "network", ptBR.error.network);
  }

  if (!response.ok) {
    throw await toApiError(response);
  }
  if (!response.body) {
    throw new ApiError(0, "network", ptBR.error.network);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parser = createSSEParser();
  let receivedBytes = false;

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      if (!receivedBytes) {
        receivedBytes = true;
        handlers.onFirstByte?.();
      }
      const chunk = decoder.decode(value, { stream: true });
      for (const event of parser.feed(chunk)) {
        handlers.onEvent(event);
      }
    }
    for (const event of parser.feed(decoder.decode())) {
      handlers.onEvent(event);
    }
    for (const event of parser.flush()) {
      handlers.onEvent(event);
    }
  } catch (error) {
    if ((error as Error).name === "AbortError" || error instanceof ApiError) {
      throw error;
    }
    throw new ApiError(0, "network", ptBR.error.network);
  }
}
