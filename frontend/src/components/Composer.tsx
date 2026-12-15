import { useState, type FormEvent, type KeyboardEvent } from "react";

import type { ProviderOption, ProviderId } from "../api/client";
import { ptBR } from "../i18n/pt-BR";

interface ComposerProps {
  sending: boolean;
  onSend: (text: string) => void;
  providers: ProviderOption[];
  provider: ProviderId;
  model: string;
  onModelChange: (provider: ProviderId, model: string) => void;
}

const MAX_LENGTH = 8000;

export function Composer({
  sending,
  onSend,
  providers,
  provider,
  model,
  onModelChange,
}: ComposerProps) {
  const [value, setValue] = useState("");

  const empty = value.trim().length === 0;
  const tooLong = value.length > MAX_LENGTH;
  const disabled = sending || empty || tooLong;

  const currentProvider = providers.find((item) => item.id === provider) ?? providers[0];
  const models = currentProvider?.models ?? [];

  function submit() {
    if (disabled) {
      return;
    }
    onSend(value);
    setValue("");
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  function handleProviderChange(nextProvider: ProviderId) {
    const next = providers.find((item) => item.id === nextProvider);
    const nextModel = next?.models[0]?.id ?? model;
    onModelChange(nextProvider, nextModel);
  }

  return (
    <form className="composer" onSubmit={handleSubmit}>
      <div className="composer__controls">
        <label className="composer__selectLabel">
          <span>{ptBR.composer.provider}</span>
          <select
            className="composer__select"
            value={provider}
            onChange={(event) => handleProviderChange(event.target.value as ProviderId)}
            disabled={sending}
          >
            {providers.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="composer__selectLabel">
          <span>{ptBR.composer.model}</span>
          <select
            className="composer__select"
            value={model}
            onChange={(event) => onModelChange(provider, event.target.value)}
            disabled={sending}
          >
            {models.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="composer__row">
        <label className="sr-only" htmlFor="composer-input">
          {ptBR.composer.placeholder}
        </label>
        <textarea
          id="composer-input"
          className="composer__input"
          rows={1}
          placeholder={ptBR.composer.placeholder}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button className="composer__send" type="submit" disabled={disabled}>
          {ptBR.composer.send}
        </button>
      </div>
    </form>
  );
}
