import { useState, type FormEvent } from "react";

import { ptBR } from "../i18n/pt-BR";

interface TokenGateProps {
  error?: string | null;
  onSubmit: (token: string) => void;
}

export function TokenGate({ error, onSubmit }: TokenGateProps) {
  const [value, setValue] = useState("");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = value.trim();
    if (token.length === 0) {
      return;
    }
    onSubmit(token);
    setValue("");
  }

  return (
    <main className="gate">
      <form className="gate__card" onSubmit={handleSubmit}>
        <h1 className="gate__title">{ptBR.app.title}</h1>
        <label className="gate__label" htmlFor="token-input">
          {ptBR.token.label}
        </label>
        <input
          id="token-input"
          className="gate__input"
          type="password"
          autoComplete="off"
          autoCapitalize="off"
          spellCheck={false}
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
        {error ? (
          <p className="gate__error" role="alert">
            {error}
          </p>
        ) : null}
        <button className="gate__submit" type="submit">
          {ptBR.token.submit}
        </button>
      </form>
    </main>
  );
}
