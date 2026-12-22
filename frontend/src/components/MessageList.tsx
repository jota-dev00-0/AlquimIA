import { useEffect, useRef } from "react";

import { ActionCard } from "./ActionCard";
import { ptBR } from "../i18n/pt-BR";
import type { ChatMessage, ChatStatus } from "../types";

function isHttpUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

interface MessageListProps {
  messages: ChatMessage[];
  status: ChatStatus;
  showWaking: boolean;
  error: string | null;
  onRetry: () => void;
}

export function MessageList({
  messages,
  status,
  showWaking,
  error,
  onRetry,
}: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages, status, error]);

  return (
    <div className="messages" aria-live="polite">
      {messages.map((message, index) => (
        <article
          key={message.id ?? `${message.role}-${index}`}
          className={`message message--${message.role}`}
        >
          <p className="message__text">{message.content}</p>
          {message.actions?.map(action => <ActionCard key={action.id} action={action} />)}
          {message.sources && message.sources.length > 0 ? (
            <div className="sources">
              <h3 className="sources__title">{ptBR.sources.title}</h3>
              <ul className="sources__list">
                {message.sources
                  .filter((source) => isHttpUrl(source.url))
                  .map((source) => (
                    <li key={source.url}>
                      <a
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {source.title || source.url}
                      </a>
                    </li>
                  ))}
              </ul>
            </div>
          ) : null}
        </article>
      ))}

      {status === "waiting" ? (
        <p className="status">
          {showWaking ? ptBR.status.waking : ptBR.status.thinking}
        </p>
      ) : null}

      {error ? (
        <div className="error" role="alert">
          <p className="error__text">{error}</p>
          <button className="retry-button" type="button" onClick={onRetry}>
            {ptBR.error.retry}
          </button>
        </div>
      ) : null}

      <div ref={bottomRef} />
    </div>
  );
}
