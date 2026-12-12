export interface SSEEvent {
  event: string;
  data: string;
}

export interface SSEParser {
  feed(chunk: string): SSEEvent[];
  flush(): SSEEvent[];
}

function findLineEnd(text: string): number {
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (char === "\n" || char === "\r") {
      return index;
    }
  }
  return -1;
}

/**
 * Pure Server-Sent Events parser. Chunks may split anywhere, including in the
 * middle of a CRLF pair. Comments (lines starting with `:`) are ignored and an
 * incomplete trailing block stays buffered until more input arrives.
 */
export function createSSEParser(): SSEParser {
  let buffer = "";
  let eventName = "";
  let dataLines: string[] = [];

  function dispatch(out: SSEEvent[]): void {
    if (dataLines.length === 0) {
      eventName = "";
      return;
    }
    out.push({ event: eventName || "message", data: dataLines.join("\n") });
    eventName = "";
    dataLines = [];
  }

  function handleLine(line: string, out: SSEEvent[]): void {
    if (line === "") {
      dispatch(out);
      return;
    }
    if (line.startsWith(":")) {
      return;
    }

    const colon = line.indexOf(":");
    let field = line;
    let value = "";
    if (colon !== -1) {
      field = line.slice(0, colon);
      value = line.slice(colon + 1);
      if (value.startsWith(" ")) {
        value = value.slice(1);
      }
    }

    if (field === "event") {
      eventName = value;
    } else if (field === "data") {
      dataLines.push(value);
    }
  }

  function feed(chunk: string): SSEEvent[] {
    buffer += chunk;
    const out: SSEEvent[] = [];

    for (;;) {
      const index = findLineEnd(buffer);
      if (index === -1) {
        break;
      }

      let consume = 1;
      if (buffer[index] === "\r") {
        if (index + 1 >= buffer.length) {
          // A trailing CR might be the first half of a CRLF pair: wait.
          break;
        }
        if (buffer[index + 1] === "\n") {
          consume = 2;
        }
      }

      const line = buffer.slice(0, index);
      buffer = buffer.slice(index + consume);
      handleLine(line, out);
    }

    return out;
  }

  function flush(): SSEEvent[] {
    const out: SSEEvent[] = [];
    if (buffer.endsWith("\r")) {
      buffer = buffer.slice(0, -1);
    }
    if (buffer.length > 0) {
      handleLine(buffer, out);
      buffer = "";
    }
    dispatch(out);
    return out;
  }

  return { feed, flush };
}
