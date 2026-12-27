/**
 * AI Agent SSE streaming client (/api/v1/agent/chat/stream).
 * Handles partial chunks, multiple events per chunk, and stream termination.
 */

import { clearAuthSession, getState, setState } from "../state.js";
import { fetchCart } from "./cart.js";
import { ApiError } from "./client.js";

/**
 * Parse complete SSE frames from a text buffer, returning { events, remainder }.
 */
export function parseSseBuffer(rawBuffer) {
  const normalized = rawBuffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const remainder = blocks.pop() ?? "";
  const events = [];

  for (const block of blocks) {
    if (!block.trim()) continue;
    let eventName = "message";
    const dataLines = [];

    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length > 0) {
      const rawData = dataLines.join("\n");
      let parsed = rawData;
      try {
        parsed = JSON.parse(rawData);
      } catch {
        // Keep raw string if not JSON
      }
      events.push({ event: eventName, data: parsed });
    }
  }

  return { events, remainder };
}

export async function streamAgentChat(message, callbacks = {}) {
  const { token, chatMessages } = getState();
  if (!token) {
    throw new ApiError(401, "missing_token", "Please set your profile or sign in first.");
  }

  const userMsg = { role: "user", text: message, timestamp: new Date().toISOString() };
  setState({
    chatMessages: [...chatMessages, userMsg],
    agentActivity: [{ stage: "connecting", label: "Sending request to Genie..." }],
    geniePanelOpen: true,
    isStreaming: true,
    lastError: null,
  });

  try {
    const response = await fetch("/api/v1/agent/chat/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ message }),
    });

    if (response.status === 401) {
      clearAuthSession();
      throw new ApiError(401, "unauthorized", "Session expired. Please sign in again.");
    }

    if (!response.ok || !response.body) {
      const errData = await response.json().catch(() => ({}));
      throw new ApiError(
        response.status,
        errData?.error?.code || "stream_error",
        errData?.error?.message || `Agent stream failed (${response.status})`
      );
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let finalAgentPayload = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const { events, remainder } = parseSseBuffer(buffer);
      buffer = remainder;

      for (const evt of events) {
        if (evt.event === "status") {
          const stage = evt.data?.stage || "working";
          setState({
            agentActivity: [
              ...getState().agentActivity,
              { stage, label: `Stage: ${stage}` },
            ],
          });
          callbacks.onStatus?.(evt.data);
        } else if (evt.event === "tool_call") {
          const tool = evt.data?.tool || "tool";
          setState({
            agentActivity: [
              ...getState().agentActivity,
              { stage: "tool_call", label: `Executed ${tool}` },
            ],
          });
          callbacks.onToolCall?.(evt.data);
        } else if (evt.event === "message") {
          finalAgentPayload = evt.data;
          const aiMsg = {
            role: "assistant",
            text: evt.data?.message || "",
            payload: evt.data,
            timestamp: new Date().toISOString(),
          };
          setState({
            chatMessages: [...getState().chatMessages, aiMsg],
          });
          callbacks.onMessage?.(evt.data);
        } else if (evt.event === "done") {
          callbacks.onDone?.();
        }
      }
    }

    if (buffer.trim()) {
      const { events } = parseSseBuffer(`${buffer}\n\n`);
      for (const evt of events) {
        if (evt.event === "message") {
          finalAgentPayload = evt.data;
        }
      }
    }

    if (finalAgentPayload?.tool_calls?.includes("add_to_cart")) {
      await fetchCart().catch(() => {});
    }

    return finalAgentPayload;
  } finally {
    setState({ isStreaming: false });
  }
}

