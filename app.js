let client = null;
let currentRoom = "";
const clientId = "phone_" + Math.random().toString(36).substring(2, 10);
let joyX = 0;
let joyY = 0;
let joyActive = false;
const MAX_SPEED = 22;

function showView(viewId) {
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.getElementById(viewId).classList.add("active");
}

function setWatermark(visible) {
  document.getElementById("watermark").style.display = visible ? "block" : "none";
}

function sendToPC(payload) {
  if (client && client.connected && currentRoom) {
    payload.client_id = clientId;
    client.publish("ellteam/phonelink/" + currentRoom + "/to_pc", JSON.stringify(payload));
  }
}

function connectToPC() {
  const code = document.getElementById("room-input").value.trim();
  const err = document.getElementById("connect-error");

  if (typeof mqtt === "undefined") {
    err.textContent = "FEL: MQTT-biblioteket laddades inte (kontrollera CDN-länken i index.html).";
    return;
  }

  if (code.length !== 4 || isNaN(code)) {
    err.textContent = "Skriv in en 4-siffrig rumskod.";
    return;
  }

  currentRoom = code;
  err.textContent = "Kopplar upp mot broker...";

  if (client) {
    client.end(true);
  }

  const host = ["broker", "hivemq", "com"].join(".");
  const brokerUrl = "wss://" + host + ":8884/mqtt";

  try {
    client = mqtt.connect(brokerUrl, {
      connectTimeout: 6000,
      reconnectPeriod: 0
    });
  } catch (e) {
    err.textContent = "Krasch vid start: " + e.message;
    return;
  }

  const timeout = setTimeout(() => {
    if (document.getElementById("connect-view").classList.contains("active")) {
      err.textContent = "Timeout (6s): Fick inget svar från rum " + code + ". Är Host PC igång?";
    }
  }, 6000);

  client.on("connect", () => {
    err.textContent = "Ansluten till server! Väntar på dator (" + code + ")...";
    client.subscribe("ellteam/phonelink/" + currentRoom + "/to_phone", (subErr) => {
      if (subErr) {
        err.textContent = "Subscribe-fel: " + subErr.message;
      } else {
        sendToPC({ type: "join" });
      }
    });
  });

  client.on("message", (topic, message) => {
    clearTimeout(timeout);
    const data = JSON.parse(message.toString());

    if (data.type === "hello") {
      err.textContent = "";
      setWatermark(data.show_watermark);
      document.getElementById("connected-pc-label").textContent = "🖥️ " + data.pc_name;
      if (data.pin_required) {
        document.getElementById("pin-pc-name").textContent = data.pc_name + " kräver PIN-kod";
        document.getElementById("pin-input").value = "";
        document.getElementById("pin-error").textContent = "";
        showView("pin-view");
      } else {
        showView("control-view");
      }
    }

    if (data.type === "auth_result") {
      if (data.success) {
        setWatermark(data.show_watermark);
        showView("control-view");
      } else {
        document.getElementById("pin-error").textContent = "Fel PIN-kod, försök igen.";
      }
    }
  });

  client.on("error", (e) => {
    clearTimeout(timeout);
    err.textContent = "MQTT Error: " + (e && e.message ? e.message : JSON.stringify(e));
  });

  client.on("close", () => {
    if (
      document.getElementById("connect-view").classList.contains("active") &&
      err.textContent === "Kopplar upp mot broker..."
    ) {
      clearTimeout(timeout);
      err.textContent = "Anslutningen stängdes av servern eller brandväggen (port 8884).";
    }
  });
}

function submitPin() {
  const pin = document.getElementById("pin-input").value.trim();
  sendToPC({ type: "auth", pin: pin });
}

function disconnect() {
  if (client) client.end();
  currentRoom = "";
  setWatermark(false);
  showView("connect-view");
}

function sendClick(button) {
  sendToPC({ type: "click", button: button });
}
const base = document.getElementById("joystick-base");
const knob = document.getElementById("joystick-knob");
const maxRadius = 68;

function handleJoystickMove(clientX, clientY) {
  const rect = base.getBoundingClientRect();
  const centerX = rect.left + rect.width / 2;
  const centerY = rect.top + rect.height / 2;

  let dx = clientX - centerX;
  let dy = clientY - centerY;
  const distance = Math.hypot(dx, dy);

  if (distance > maxRadius) {
    dx = (dx / distance) * maxRadius;
    dy = (dy / distance) * maxRadius;
  }

  knob.style.transform = "translate(calc(-50% + " + dx + "px), calc(-50% + " + dy + "px))";
  joyX = dx / maxRadius;
  joyY = dy / maxRadius;
}

function resetJoystick() {
  joyActive = false;
  joyX = 0;
  joyY = 0;
  knob.style.transform = "translate(-50%, -50%)";
}

base.addEventListener("touchstart", (e) => {
  e.preventDefault();
  joyActive = true;
  handleJoystickMove(e.touches[0].clientX, e.touches[0].clientY);
});

base.addEventListener("touchmove", (e) => {
  e.preventDefault();
  if (joyActive) handleJoystickMove(e.touches[0].clientX, e.touches[0].clientY);
});

base.addEventListener("touchend", resetJoystick);
base.addEventListener("touchcancel", resetJoystick);

setInterval(() => {
  if (joyActive && (Math.abs(joyX) > 0.08 || Math.abs(joyY) > 0.08)) {
    sendToPC({
      type: "move",
      dx: Math.round(joyX * MAX_SPEED),
      dy: Math.round(joyY * MAX_SPEED)
    });
  }
}, 25);

const hiddenInput = document.getElementById("hidden-input");

function openKeyboard() {
  hiddenInput.value = " ";
  hiddenInput.focus();
}

function sendKey(keyName) {
  sendToPC({ type: "key", key: keyName });
}

hiddenInput.addEventListener("input", () => {
  const val = hiddenInput.value;
  if (val.length === 0) {
    sendKey("backspace");
  } else if (val.length > 1) {
    const typed = val.slice(1);
    sendToPC({ type: "text", text: typed });
  }
  hiddenInput.value = " ";
});

hiddenInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    sendKey("enter");
  }
});