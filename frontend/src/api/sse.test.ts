import { describe, expect, it } from "vitest";

import { createSSEParser } from "./sse";

describe("sse parser", () => {
  it("parses a complete event block", () => {
    const parser = createSSEParser();
    const events = parser.feed('event: token\ndata: {"text":"oi"}\n\n');

    expect(events).toEqual([{ event: "token", data: '{"text":"oi"}' }]);
  });

  it("accepts CRLF line endings", () => {
    const parser = createSSEParser();
    const events = parser.feed('event: done\r\ndata: {"message_id":"1"}\r\n\r\n');

    expect(events).toEqual([{ event: "done", data: '{"message_id":"1"}' }]);
  });

  it("handles a CRLF pair split across chunks", () => {
    const parser = createSSEParser();

    expect(parser.feed('event: token\r\ndata: {"text":"a"}\r')).toEqual([]);
    const events = parser.feed("\n\r\n");

    expect(events).toEqual([{ event: "token", data: '{"text":"a"}' }]);
  });

  it("keeps incomplete fragments until the block is closed", () => {
    const parser = createSSEParser();

    expect(parser.feed("event: token\ndata: par")).toEqual([]);
    expect(parser.feed("tial")).toEqual([]);
    const events = parser.feed("\n\n");

    expect(events).toEqual([{ event: "token", data: "partial" }]);
  });

  it("joins multiple chunks of the same block", () => {
    const parser = createSSEParser();
    const events = [
      ...parser.feed("event: tok"),
      ...parser.feed('en\ndata: {"text":"Ol'),
      ...parser.feed('á"}\n'),
      ...parser.feed("\n"),
    ];

    expect(events).toEqual([{ event: "token", data: '{"text":"Olá"}' }]);
  });

  it("ignores comment lines", () => {
    const parser = createSSEParser();
    const events = parser.feed(": ping\n\nevent: done\ndata: {}\n\n");

    expect(events).toEqual([{ event: "done", data: "{}" }]);
  });

  it("ignores a comment-only block", () => {
    const parser = createSSEParser();

    expect(parser.feed(": keep-alive\n\n")).toEqual([]);
  });

  it("joins multiple data lines with newlines", () => {
    const parser = createSSEParser();
    const events = parser.feed("event: token\ndata: a\ndata: b\n\n");

    expect(events).toEqual([{ event: "token", data: "a\nb" }]);
  });

  it("parses several events from a single chunk", () => {
    const parser = createSSEParser();
    const events = parser.feed(
      'event: token\ndata: {"text":"a"}\n\nevent: token\ndata: {"text":"b"}\n\n',
    );

    expect(events).toEqual([
      { event: "token", data: '{"text":"a"}' },
      { event: "token", data: '{"text":"b"}' },
    ]);
  });

  it("defaults to the message event when no name is given", () => {
    const parser = createSSEParser();
    const events = parser.feed("data: solto\n\n");

    expect(events).toEqual([{ event: "message", data: "solto" }]);
  });

  it("flushes a pending block at end of stream", () => {
    const parser = createSSEParser();

    expect(parser.feed('event: done\ndata: {"message_id":"9"}\r')).toEqual([]);
    expect(parser.flush()).toEqual([{ event: "done", data: '{"message_id":"9"}' }]);
  });
});
