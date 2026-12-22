import type { Source } from "./api/client";

export type ChatRole = "user" | "assistant";

export type ChatStatus = "idle" | "waiting" | "streaming" | "done" | "error";

export interface ChatMessage {
  id?: string;
  role: ChatRole;
  content: string;
  sources?: Source[];
  pending?: boolean;
  actions?: import("./components/ActionCard").PendingAction[];
}
