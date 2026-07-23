import { API_BASE, assertLocalApiUrl, safeDeviceName } from "./shared/security";
import type { StoredDevice } from "./shared/types";

type PairResponse = {
  device_id: number;
  device_name: string;
  device_token: string;
  token_masked: string;
  permissions: string[];
};

const form = document.querySelector<HTMLFormElement>("#pair-form")!;
const statusElement = document.querySelector<HTMLDivElement>("#status")!;
const clearButton = document.querySelector<HTMLButtonElement>("#clear")!;
const nameInput = document.querySelector<HTMLInputElement>("#device-name")!;
const codeInput = document.querySelector<HTMLInputElement>("#pairing-code")!;

function status(message: string): void {
  statusElement.textContent = message;
}

async function showCurrentPairing(): Promise<void> {
  const result = await chrome.storage.local.get("wbBrowserDevice");
  const device = result.wbBrowserDevice as StoredDevice | undefined;
  status(
    device
      ? `已配对：${device.deviceName} · ${device.tokenMasked}`
      : "此浏览器尚未配对。"
  );
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const deviceName = safeDeviceName(nameInput.value);
  const pairingCode = codeInput.value.trim();
  if (!deviceName || !pairingCode) {
    status("请填写设备名称和配对码。");
    return;
  }
  const url = `${API_BASE}/browser-observations/pair`;
  assertLocalApiUrl(url);
  status("正在与本地工作台配对…");
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pairing_code: pairingCode,
        device_name: deviceName
      })
    });
    const body = (await response.json().catch(() => null)) as
      | PairResponse
      | { message?: string }
      | null;
    if (!response.ok || !body || !("device_token" in body)) {
      throw new Error(
        body && "message" in body ? body.message ?? "配对失败" : `配对失败 (${response.status})`
      );
    }
    const stored: StoredDevice = {
      deviceId: body.device_id,
      deviceName: body.device_name,
      deviceToken: body.device_token,
      tokenMasked: body.token_masked
    };
    await chrome.storage.local.set({ wbBrowserDevice: stored });
    codeInput.value = "";
    await showCurrentPairing();
  } catch (error) {
    status(error instanceof Error ? error.message : "配对失败");
  }
});

clearButton.addEventListener("click", async () => {
  await chrome.storage.local.remove("wbBrowserDevice");
  await showCurrentPairing();
});

void showCurrentPairing();
