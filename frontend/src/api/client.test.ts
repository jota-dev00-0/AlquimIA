import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  DEFAULT_MODEL_SELECTION,
  FALLBACK_MODELS,
  getStoredModelSelection,
  listModels,
  setStoredModelSelection,
  streamChat,
} from "./client";

describe("model client", () => {
  beforeEach(() => {
    const store = new Map<string, string>();
    const localStorage = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => {
        store.set(k, String(v));
      },
      removeItem: (k: string) => {
        store.delete(k);
      },
      clear: () => {
        store.clear();
      },
    };
    vi.stubGlobal("window", { localStorage });
    vi.stubGlobal("localStorage", localStorage);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("client sends provider and model", async () => {
    window.localStorage.setItem("agent.token", "t");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response("", { status: 200, headers: { "content-type": "text/event-stream" } }),
    );

    await streamChat(
      "conv-1",
      "olá",
      { onEvent: () => {} },
      { provider: "groq", model: "openai/gpt-oss-20b" },
    );

    expect(fetchMock).toHaveBeenCalledOnce();
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("POST");
    const body = JSON.parse(String(init.body));
    expect(body).toEqual({
      conversation_id: "conv-1",
      message: "olá",
      provider: "groq",
      model: "openai/gpt-oss-20b",
    });
  });

  it("uses default selection and persists local choice", async () => {
    expect(getStoredModelSelection()).toEqual(DEFAULT_MODEL_SELECTION);
    setStoredModelSelection("groq", "openai/gpt-oss-20b");
    expect(getStoredModelSelection()).toEqual({
      provider: "groq",
      model: "openai/gpt-oss-20b",
    });
  });

  it("falls back to embedded catalog when models endpoint fails", async () => {
    window.localStorage.setItem("agent.token", "t");
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("network"));
    const models = await listModels();
    expect(models).toEqual(FALLBACK_MODELS);
  });
});
