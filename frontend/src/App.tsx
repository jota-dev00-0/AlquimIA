import { useEffect, useReducer, useRef, useState } from "react";

import {
  ApiError,
  checkHealth,
  clearLastConversation,
  clearToken,
  DEFAULT_MODEL_SELECTION,
  FALLBACK_MODELS,
  errorMessageForCode,
  getLastConversation,
  getStoredModelSelection,
  getToken,
  listConversations,
  listMessages,
  listModels,
  setLastConversation,
  setStoredModelSelection,
  setToken,
  streamChat,
  type Conversation,
  type Message,
  type ModelsResponse,
  type ProviderId,
  type Source,
} from "./api/client";
import type { SSEEvent } from "./api/sse";
import { Routine } from "./components/Routine";
import { Connections } from "./components/Connections";
import { Composer } from "./components/Composer";
import { ConversationList } from "./components/ConversationList";
import { MessageList } from "./components/MessageList";
import { TokenGate } from "./components/TokenGate";
import { ptBR } from "./i18n/pt-BR";
import type { ChatMessage, ChatStatus } from "./types";

interface State {
  token: string | null;
  tokenError: string | null;
  conversations: Conversation[];
  conversationId: string | null;
  messages: ChatMessage[];
  status: ChatStatus;
  showWaking: boolean;
  error: string | null;
  lastUserText: string | null;
  drawerOpen: boolean;
}

interface ModelState {
  providers: ModelsResponse["providers"];
  provider: ProviderId;
  model: string;
}

type Action =
  | { type: "setToken"; token: string }
  | { type: "unauthorized"; message: string }
  | { type: "conversations"; items: Conversation[] }
  | { type: "open"; conversationId: string; messages: ChatMessage[] }
  | { type: "new" }
  | { type: "send"; text: string }
  | { type: "retry" }
  | { type: "waking" }
  | { type: "event"; event: SSEEvent }
  | { type: "error"; message: string }
  | { type: "drawer"; open: boolean };

function initialState(): State {
  return {
    token: getToken(),
    tokenError: null,
    conversations: [],
    conversationId: null,
    messages: [],
    status: "idle",
    showWaking: false,
    error: null,
    lastUserText: null,
    drawerOpen: false,
  };
}

function initialModelState(): ModelState {
  const stored = getStoredModelSelection();
  return {
    providers: FALLBACK_MODELS.providers,
    provider: stored.provider ?? DEFAULT_MODEL_SELECTION.provider,
    model: stored.model ?? DEFAULT_MODEL_SELECTION.model,
  };
}

function parseData(raw: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value === "object" && value !== null) {
      return value as Record<string, unknown>;
    }
  } catch {
    // Malformed payload: ignore the event.
  }
  return null;
}

function lastAssistantIndex(messages: ChatMessage[]): number {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index].role === "assistant") {
      return index;
    }
  }
  return -1;
}

function parseSources(value: unknown): Source[] {
  if (!Array.isArray(value)) {
    return [];
  }
  const sources: Source[] = [];
  for (const item of value) {
    if (typeof item !== "object" || item === null) {
      continue;
    }
    const record = item as Record<string, unknown>;
    if (
      typeof record.url === "string" &&
      (record.url.startsWith("http://") || record.url.startsWith("https://"))
    ) {
      sources.push({
        title: typeof record.title === "string" ? record.title : "",
        url: record.url,
      });
    }
  }
  return sources;
}

function reduceEvent(state: State, event: SSEEvent): State {
  const data = parseData(event.data);
  if (!data) {
    return state;
  }

  switch (event.event) {
    case "conversation": {
      const id = typeof data.conversation_id === "string" ? data.conversation_id : "";
      if (!id) {
        return state;
      }
      const existing = state.conversations.find((item) => item.id === id);
      const others = state.conversations.filter((item) => item.id !== id);
      const conversation: Conversation = {
        id,
        title: existing?.title ?? (state.lastUserText ?? "").slice(0, 60),
        updated_at: new Date().toISOString(),
      };
      return {
        ...state,
        conversationId: id,
        conversations: [conversation, ...others],
      };
    }
    case "token": {
      const text = typeof data.text === "string" ? data.text : "";
      if (!text) {
        return state;
      }
      const messages = [...state.messages];
      const index = lastAssistantIndex(messages);
      if (index === -1) {
        messages.push({ role: "assistant", content: text });
      } else {
        messages[index] = {
          ...messages[index],
          content: messages[index].content + text,
        };
      }
      return { ...state, messages, status: "streaming", showWaking: false };
    }
    case "sources": {
      const sources = parseSources(data.sources);
      if (sources.length === 0) {
        return state;
      }
      const messages = [...state.messages];
      const index = lastAssistantIndex(messages);
      if (index === -1) {
        messages.push({ role: "assistant", content: "", sources });
      } else {
        messages[index] = { ...messages[index], sources };
      }
      return { ...state, messages };
    }
    case "action": {
      const messages = [...state.messages];
      const index = lastAssistantIndex(messages);
      if (index !== -1) {
        const action = data as unknown as import("./components/ActionCard").PendingAction;
        messages[index] = { ...messages[index], actions: [...(messages[index].actions ?? []), action] };
      }
      return { ...state, messages };
    }
    case "done": {
      const messages = [...state.messages];
      const index = lastAssistantIndex(messages);
      if (index !== -1) {
        messages[index] = { ...messages[index], pending: false, id: typeof data.message_id === "string" ? data.message_id : messages[index].id };
      }
      return { ...state, messages, status: "done", showWaking: false };
    }
    case "error": {
      const code = typeof data.code === "string" ? data.code : "internal";
      return {
        ...state,
        status: "error",
        showWaking: false,
        error: errorMessageForCode(code),
      };
    }
    default:
      return state;
  }
}

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "setToken":
      return { ...state, token: action.token, tokenError: null };
    case "unauthorized":
      clearToken();
      return {
        ...state,
        token: null,
        tokenError: action.message,
        conversations: [],
        conversationId: null,
        messages: [],
        status: "idle",
      };
    case "conversations":
      return { ...state, conversations: action.items };
    case "open":
      return {
        ...state,
        conversationId: action.conversationId,
        messages: action.messages,
        status: "idle",
        error: null,
        showWaking: false,
        drawerOpen: false,
      };
    case "new":
      return {
        ...state,
        conversationId: null,
        messages: [],
        status: "idle",
        error: null,
        showWaking: false,
        lastUserText: null,
        drawerOpen: false,
      };
    case "send":
      return {
        ...state,
        messages: [
          ...state.messages,
          { role: "user", content: action.text },
          { role: "assistant", content: "", pending: true },
        ],
        status: "waiting",
        showWaking: false,
        error: null,
        lastUserText: action.text,
        drawerOpen: false,
      };
    case "retry": {
      const messages = [...state.messages];
      const index = lastAssistantIndex(messages);
      if (index !== -1) {
        messages.splice(index, 1);
      }
      return {
        ...state,
        messages,
        status: "waiting",
        showWaking: false,
        error: null,
      };
    }
    case "waking":
      return state.status === "waiting" ? { ...state, showWaking: true } : state;
    case "event":
      return reduceEvent(state, action.event);
    case "error":
      return {
        ...state,
        status: "error",
        showWaking: false,
        error: action.message,
      };
    case "drawer":
      return { ...state, drawerOpen: action.open };
    default:
      return state;
  }
}

function toChatMessages(messages: Message[]): ChatMessage[] {
  return messages.map((message) => ({
    id: message.id,
    role: message.role === "user" ? "user" : "assistant",
    content: message.content,
    sources: message.sources ?? undefined,
    actions: message.actions ?? [],
  }));
}

export default function App() {
  const [routineOpen, setRoutineOpen] = useState(window.location.hash === "#routine");
  const [connectionsOpen, setConnectionsOpen] = useState(window.location.hash === "#connections");
  const [state, dispatch] = useReducer(reducer, undefined, initialState);
  const [modelState, setModelState] = useState<ModelState>(initialModelState);
  const stateRef = useRef(state);
  stateRef.current = state;
  const modelRef = useRef(modelState);
  modelRef.current = modelState;

  useEffect(() => {
    const sync = () => { setConnectionsOpen(window.location.hash === '#connections'); setRoutineOpen(window.location.hash === '#routine'); };
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);

  function handleApiError(error: unknown): void {
    if (error instanceof ApiError && error.code === "unauthorized") {
      dispatch({ type: "unauthorized", message: ptBR.error.tokenInvalid });
      return;
    }
    const message =
      error instanceof ApiError
        ? errorMessageForCode(error.code)
        : ptBR.error.network;
    dispatch({ type: "error", message });
  }

  useEffect(() => {
    void checkHealth().catch(() => {
      // Warm-up only: failures are ignored on purpose.
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    listModels()
      .then((catalog) => {
        if (cancelled) return;
        const stored = getStoredModelSelection();
        const providerExists = catalog.providers.some((p) => p.id === stored.provider);
        const provider = providerExists ? stored.provider : catalog.default.provider;
        const providerEntry = catalog.providers.find((p) => p.id === provider) ?? catalog.providers[0];
        const modelExists = providerEntry?.models.some((m) => m.id === stored.model);
        const model = modelExists ? stored.model : (provider === catalog.default.provider ? catalog.default.model : providerEntry?.models[0]?.id ?? DEFAULT_MODEL_SELECTION.model);
        setModelState({ providers: catalog.providers, provider, model });
        setStoredModelSelection(provider, model);
      })
      .catch(() => {
        // fallback embedded catalog already set
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!state.token) {
      return;
    }
    let cancelled = false;
    listConversations()
      .then((items) => {
        if (!cancelled) {
          dispatch({ type: "conversations", items });
        }
      })
      .catch((error: unknown) => {
        if (!cancelled && error instanceof ApiError && error.code === "unauthorized") {
          dispatch({ type: "unauthorized", message: ptBR.error.tokenInvalid });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [state.token]);

  useEffect(() => {
    if (!state.token) {
      return;
    }
    const lastId = getLastConversation();
    if (!lastId) {
      return;
    }
    let cancelled = false;
    listMessages(lastId)
      .then((items) => {
        if (!cancelled) {
          dispatch({
            type: "open",
            conversationId: lastId,
            messages: toChatMessages(items),
          });
        }
      })
      .catch((error: unknown) => {
        if (cancelled) {
          return;
        }
        if (error instanceof ApiError && error.status === 404) {
          clearLastConversation();
        }
      });
    return () => {
      cancelled = true;
    };
  }, [state.token]);

  useEffect(() => {
    if (state.conversationId) {
      setLastConversation(state.conversationId);
    }
  }, [state.conversationId]);

  async function runStream(
    text: string,
    conversationId: string | null,
    echoUser: boolean,
  ): Promise<void> {
    dispatch(echoUser ? { type: "send", text } : { type: "retry" });
    const timer = window.setTimeout(() => dispatch({ type: "waking" }), 3000);
    try {
      const selection = { provider: modelRef.current.provider, model: modelRef.current.model };
      await streamChat(conversationId, text, {
        onFirstByte: () => window.clearTimeout(timer),
        onEvent: (event) => dispatch({ type: "event", event }),
      }, selection);
    } catch (error) {
      handleApiError(error);
    } finally {
      window.clearTimeout(timer);
    }
  }

  function handleModelChange(provider: ProviderId, model: string): void {
    setModelState((current) => ({ ...current, provider, model }));
    setStoredModelSelection(provider, model);
  }

  async function openConversation(id: string): Promise<void> {
    try {
      const items = await listMessages(id);
      setLastConversation(id);
      dispatch({
        type: "open",
        conversationId: id,
        messages: toChatMessages(items),
      });
    } catch (error) {
      handleApiError(error);
    }
  }

  function retry(): void {
    const { lastUserText, conversationId } = stateRef.current;
    if (!lastUserText) {
      return;
    }
    void runStream(lastUserText, conversationId, false);
  }

  function handleToken(token: string): void {
    setToken(token);
    dispatch({ type: "setToken", token });
  }

  if (!state.token) {
    return <TokenGate error={state.tokenError} onSubmit={handleToken} />;
  }

  const sending = state.status === "waiting" || state.status === "streaming";

  return (
    <div className="app">
      <ConversationList
        conversations={state.conversations}
        activeId={state.conversationId}
        open={state.drawerOpen}
        onClose={() => dispatch({ type: "drawer", open: false })}
        onSelect={(id) => void openConversation(id)}
        onNew={() => {
          clearLastConversation();
          dispatch({ type: "new" });
        }}
      />
      <main className="chat">
        <header className="chat__header">
          <button
            className="icon-button drawer-toggle"
            type="button"
            aria-label={ptBR.conversations.title}
            onClick={() => dispatch({ type: "drawer", open: true })}
          >
            ☰
          </button>
          <h1 className="chat__title">{ptBR.app.title}</h1>
          <button onClick={() => { window.location.hash = routineOpen ? "" : "routine"; }}> {routineOpen ? "Voltar" : "Rotina"} </button>
          <button onClick={() => { setConnectionsOpen(!connectionsOpen); window.location.hash = connectionsOpen ? '' : 'connections'; }}>{connectionsOpen ? ptBR.connections.back : ptBR.connections.title}</button>
        </header>
        {routineOpen ? <Routine /> : connectionsOpen ? <Connections /> : <>
        <MessageList
          messages={state.messages}
          status={state.status}
          showWaking={state.showWaking}
          error={state.error}
          onRetry={retry}
        />
        <Composer
          sending={sending}
          onSend={(text) =>
            void runStream(text, stateRef.current.conversationId, true)
          }
          providers={modelState.providers}
          provider={modelState.provider}
          model={modelState.model}
          onModelChange={handleModelChange}
        />
        </>}
      </main>
    </div>
  );
}
