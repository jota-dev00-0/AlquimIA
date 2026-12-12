import { useState, type FormEvent, type KeyboardEvent } from "react";

import { ptBR } from "../i18n/pt-BR";

interface ComposerProps {
  sending: boolean;
  onSend: (text: string) => void;
}

const MAX_LENGTH = 8000;

export function Composer({ sending, onSend }: ComposerProps) {
  const [value, setValue] = useState("");

  const empty = value.trim().length === 0;
  const tooLong = value.length > MAX_LENGTH;
  const disabled = sending || empty || tooLong;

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

  return (
    <form className="composer" onSubmit={handleSubmit}>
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
    </form>
  );
}
