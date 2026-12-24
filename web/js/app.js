const conversation = document.querySelector("#conversation");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const newChatButton = document.querySelector("#new-chat");
let messages = [];
let busy = false;

function scrollToLatest() {
  conversation.scrollTop = conversation.scrollHeight;
}

function removeWelcome() {
  document.querySelector("#welcome")?.remove();
}

function addMessage(role, text = "", options = {}) {
  removeWelcome();
  const row = document.createElement("div");
  row.className = `message-row ${role === "user" ? "user" : "assistant"}${options.error ? " error-message" : ""}`;
  if (role !== "user") {
    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = "CS";
    avatar.setAttribute("aria-hidden", "true");
    row.append(avatar);
  }
  const content = document.createElement("div");
  content.className = "message-content";
  if (options.loading) {
    content.innerHTML =
      '<span class="typing-dots" aria-label="Bookabook AI sedang mengetik"><i></i><i></i><i></i></span>';
  } else {
    content.textContent = text;
  }
  row.append(content);
  conversation.append(row);
  scrollToLatest();
  return { row, content };
}

function setBusy(value) {
  busy = value;
  sendButton.disabled = value;
  newChatButton.disabled = value;
  input.disabled = value;
}

function resizeInput() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
}

function appendDelta(contentNode, delta) {
  contentNode.textContent += delta;
  scrollToLatest();
}

async function streamReply(assistantContent) {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({ messages }),
  });
  if (!response.ok) {
    let detail = "Backend chat gagal memproses pesan.";
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  if (!response.body)
    throw new Error("Browser tidak mendukung streaming response.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let fullText = "";
  let done = false;
  while (!done) {
    const part = await reader.read();
    done = part.done;
    buffer += decoder.decode(part.value || new Uint8Array(), { stream: !done });
    const events = buffer.split(/\r?\n\r?\n/);
    buffer = events.pop() || "";
    for (const event of events) {
      const data = event
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim())
        .join("\n");
      if (!data || data === "[DONE]") continue;
      let payload;
      try {
        payload = JSON.parse(data);
      } catch (_) {
        continue;
      }
      if (payload.error) throw new Error(payload.error);
      const choice = payload.choices?.[0];
      const delta = choice?.delta?.content ?? choice?.message?.content;
      if (typeof delta === "string") {
        fullText += delta;
        appendDelta(assistantContent, delta);
      }
    }
  }
  if (!fullText.trim()) throw new Error("Hermes mengembalikan jawaban kosong.");
  return fullText;
}

async function sendMessage(rawText) {
  const text = rawText.trim();
  if (!text || busy) return;
  addMessage("user", text);
  messages.push({ role: "user", content: text });
  input.value = "";
  resizeInput();
  const assistant = addMessage("assistant", "", { loading: true });
  setBusy(true);
  try {
    const answer = await streamReply(assistant.content);
    messages.push({ role: "assistant", content: answer });
  } catch (error) {
    assistant.row.remove();
    addMessage(
      "assistant",
      error.message || "Terjadi kendala. Coba lagi sebentar ya.",
      { error: true },
    );
    // Keep only completed turns when retrying after a backend failure.
    messages.pop();
  } finally {
    setBusy(false);
    input.focus();
    scrollToLatest();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(input.value);
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

input.addEventListener("input", resizeInput);
newChatButton.addEventListener("click", () => {
  if (busy) return;
  messages = [];
  conversation.replaceChildren();
  const welcome = document.createElement("div");
  welcome.className = "welcome";
  welcome.id = "welcome";
  welcome.innerHTML =
    '<div class="welcome-icon" aria-hidden="true"><span>CS</span></div><p class="eyebrow">BOOKABOOK AI SUPPORT</p><h1>Ada yang bisa<br>aku bantu?</h1><p class="welcome-copy">Tanyakan apa saja seputar Bookabook, Kelas Karya, dan Karya Raya.</p><div class="suggestions" aria-label="Contoh pertanyaan"><button type="button" class="suggestion">Apa itu program ByMe?</button><button type="button" class="suggestion">Kelas apa saja yang tersedia?</button><button type="button" class="suggestion">Bagaimana cara mendaftar?</button></div>';
  conversation.append(welcome);
  bindSuggestions();
  input.value = "";
  resizeInput();
  input.focus();
});

function bindSuggestions() {
  document.querySelectorAll(".suggestion").forEach((button) => {
    button.addEventListener("click", () => sendMessage(button.textContent));
  });
}
bindSuggestions();
