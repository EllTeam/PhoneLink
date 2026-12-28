let ws = null;
let joyX = 0;
let joyY = 0;
let joyActive = false;
const MAX_SPEED = 22;

const savedIp = localStorage.getItem("remotehub_ip");
if (savedIp) {
  document.getElementById("ip-input").value = savedIp;
}

function showView(viewId) {
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.getElementById(viewId).classList.add("active");
}

function setWatermark(visible) {
  document.getElementById("watermark").style.display = visible ? "block" : "none";
}

function connectToPC() {
  const ip = document.getElementById("ip-input").value.trim().replaceAll(",", ".");
  const err = document.getElementById("connect-error");
  if (!ip) {
    err.textContent = "Skriv in datorns IP-adress.";
    return;
  }

  err.textContent = "Ansluter...";
  localStorage.setItem("remotehub_ip", ip);

  try {
    ws = new WebSocket("ws://" + ip + ":8765/ws");
  } catch (e) {
    err.textContent = "Blockerad av webbläsaren (HTTPS/HTTP).";
    return;
  }

  ws.onopen = () => {
    err.textContent = "";
  };

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);

    if (data.type === "hello") {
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
  };

  ws.onerror = () => {
    err.textContent = "Kunde inte nå datorn. Är Host PC igång på samma Wi-Fi?";
  };

  ws.onclose = () => {
    setWatermark(false);
    showView("connect-view");
  };
}

function submitPin() {
  const pin = document.getElementById("pin-input").value.trim();
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "auth", pin: pin }));
  }
}

function disconnect() {
  if (ws) ws.close();
  setWatermark(false);
  showView("connect-view");
}

function sendClick(button) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "click", button: button }));
  }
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
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(
        JSON.stringify({
          type: "move",
          dx: Math.round(joyX * MAX_SPEED),
          dy: Math.round(joyY * MAX_SPEED)
        })
      );
    }
  }
}, 16);

const hiddenInput = document.getElementById("hidden-input");

function openKeyboard() {
  hiddenInput.value = " ";
  hiddenInput.focus();
}

function sendKey(keyName) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "key", key: keyName }));
  }
}

hiddenInput.addEventListener("input", () => {
  const val = hiddenInput.value;
  if (val.length === 0) {
    sendKey("backspace");
  } else if (val.length > 1) {
    const typed = val.slice(1);
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "text", text: typed }));
    }
  }
  hiddenInput.value = " ";
});

hiddenInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    sendKey("enter");
  }
});
