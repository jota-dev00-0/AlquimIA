import type { Conversation } from "../api/client";
import { ptBR } from "../i18n/pt-BR";

interface ConversationListProps {
  conversations: Conversation[];
  activeId: string | null;
  open: boolean;
  onClose: () => void;
  onSelect: (id: string) => void;
  onNew: () => void;
}

export function ConversationList({
  conversations,
  activeId,
  open,
  onClose,
  onSelect,
  onNew,
}: ConversationListProps) {
  return (
    <>
      {open ? (
        <div className="backdrop" onClick={onClose} aria-hidden="true" />
      ) : null}
      <aside className={`sidebar${open ? " sidebar--open" : ""}`}>
        <div className="sidebar__head">
          <h2 className="sidebar__title">{ptBR.conversations.title}</h2>
          <button className="icon-button" type="button" onClick={onClose}>
            ×
          </button>
        </div>
        <button className="new-button" type="button" onClick={onNew}>
          {ptBR.conversations.new}
        </button>
        {conversations.length === 0 ? (
          <p className="sidebar__empty">{ptBR.conversations.empty}</p>
        ) : (
          <ul className="sidebar__list">
            {conversations.map((conversation) => (
              <li key={conversation.id}>
                <button
                  className={`conversation${
                    conversation.id === activeId ? " conversation--active" : ""
                  }`}
                  type="button"
                  onClick={() => onSelect(conversation.id)}
                >
                  {conversation.title}
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
    </>
  );
}
