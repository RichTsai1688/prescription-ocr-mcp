const state = {
  records: [],
  busy: false,
  stream: null,
};

const elements = {
  status: document.querySelector("#status"),
  refreshButton: document.querySelector("#refreshButton"),
  form: document.querySelector("#prescriptionForm"),
  prescriptionId: document.querySelector("#prescriptionId"),
  patientName: document.querySelector("#patientName"),
  clinicName: document.querySelector("#clinicName"),
  productName: document.querySelector("#productName"),
  prescriptionDatetime: document.querySelector("#prescriptionDatetime"),
  newButton: document.querySelector("#newButton"),
  tableBody: document.querySelector("#prescriptionTableBody"),
  cameraPreview: document.querySelector("#cameraPreview"),
  cameraBox: document.querySelector(".camera-box"),
  startCameraButton: document.querySelector("#startCameraButton"),
  captureButton: document.querySelector("#captureButton"),
  captureCanvas: document.querySelector("#captureCanvas"),
  fileInput: document.querySelector("#fileInput"),
};

function setStatus(message) {
  elements.status.textContent = message;
}

function setBusy(isBusy) {
  state.busy = isBusy;
  document.querySelectorAll("button").forEach((button) => {
    button.disabled = isBusy;
  });
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: options.body instanceof FormData ? {} : { "Content-Type": "application/json" },
    ...options,
  });

  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const errorBody = await response.json();
      message = errorBody.detail || message;
    } catch (_error) {
      message = response.statusText || message;
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return null;
  }
  return response.json();
}

function readForm() {
  return {
    patient_name: elements.patientName.value.trim(),
    clinic_name: elements.clinicName.value.trim(),
    product_name: elements.productName.value.trim(),
    prescription_datetime: elements.prescriptionDatetime.value.trim(),
  };
}

function fillForm(record = {}) {
  elements.prescriptionId.value = record.id || "";
  elements.patientName.value = record.patient_name || "";
  elements.clinicName.value = record.clinic_name || "";
  elements.productName.value = record.product_name || "";
  elements.prescriptionDatetime.value = record.prescription_datetime || "";
  elements.patientName.focus();
}

function renderTable() {
  if (!state.records.length) {
    elements.tableBody.innerHTML = '<tr><td colspan="5" class="empty-cell">目前沒有處方簽資料</td></tr>';
    return;
  }

  elements.tableBody.replaceChildren(
    ...state.records.map((record) => {
      const row = document.createElement("tr");
      row.innerHTML = `
        <td>${escapeHtml(record.patient_name || "")}</td>
        <td>${escapeHtml(record.clinic_name || "")}</td>
        <td>${escapeHtml(record.product_name || "")}</td>
        <td>${escapeHtml(record.prescription_datetime || "")}</td>
        <td>
          <div class="row-actions">
            <button type="button" data-action="edit" data-id="${record.id}">編輯</button>
            <button type="button" class="delete-button" data-action="delete" data-id="${record.id}">刪除</button>
          </div>
        </td>
      `;
      return row;
    }),
  );
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function loadPrescriptions() {
  setBusy(true);
  try {
    state.records = await requestJson("/api/prescriptions");
    renderTable();
    setStatus(`已載入 ${state.records.length} 筆資料`);
  } catch (error) {
    setStatus(`載入失敗：${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function savePrescription(event) {
  event.preventDefault();
  const id = elements.prescriptionId.value;
  const payload = readForm();
  const url = id ? `/api/prescriptions/${id}` : "/api/prescriptions";
  const method = id ? "PUT" : "POST";

  setBusy(true);
  try {
    const saved = await requestJson(url, {
      method,
      body: JSON.stringify(payload),
    });
    fillForm(saved);
    await loadPrescriptions();
    setStatus(id ? "已更新處方簽" : "已新增處方簽");
  } catch (error) {
    setStatus(`儲存失敗：${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function deletePrescription(id) {
  if (!window.confirm("確定要刪除此筆處方簽？")) {
    return;
  }

  setBusy(true);
  try {
    await requestJson(`/api/prescriptions/${id}`, { method: "DELETE" });
    if (elements.prescriptionId.value === String(id)) {
      fillForm();
    }
    await loadPrescriptions();
    setStatus("已刪除處方簽");
  } catch (error) {
    setStatus(`刪除失敗：${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function startCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    setStatus("此瀏覽器不支援相機擷取");
    return;
  }

  setBusy(true);
  try {
    state.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false,
    });
    elements.cameraPreview.srcObject = state.stream;
    elements.cameraBox.classList.add("is-live");
    setStatus("相機已開啟");
  } catch (error) {
    setStatus(`相機開啟失敗：${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function captureOcr() {
  if (!state.stream) {
    setStatus("請先開啟相機");
    return;
  }

  const video = elements.cameraPreview;
  const canvas = elements.captureCanvas;
  canvas.width = video.videoWidth || 1280;
  canvas.height = video.videoHeight || 960;
  canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  if (!blob) {
    setStatus("拍照失敗");
    return;
  }
  await uploadForOcr(new File([blob], "camera.jpg", { type: "image/jpeg" }));
}

async function uploadForOcr(file) {
  const formData = new FormData();
  formData.append("file", file);

  setBusy(true);
  try {
    const fields = await requestJson("/api/ocr", {
      method: "POST",
      body: formData,
    });
    fillForm({ ...readForm(), ...fields, id: elements.prescriptionId.value });
    setStatus("OCR 已填入欄位，請確認後儲存");
  } catch (error) {
    setStatus(`OCR 失敗：${error.message}`);
  } finally {
    setBusy(false);
  }
}

elements.form.addEventListener("submit", savePrescription);
elements.newButton.addEventListener("click", () => {
  fillForm();
  setStatus("已切換為新增模式");
});
elements.refreshButton.addEventListener("click", loadPrescriptions);
elements.startCameraButton.addEventListener("click", startCamera);
elements.captureButton.addEventListener("click", captureOcr);
elements.fileInput.addEventListener("change", async (event) => {
  const [file] = event.target.files;
  if (file) {
    await uploadForOcr(file);
    event.target.value = "";
  }
});

elements.tableBody.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) {
    return;
  }
  const record = state.records.find((item) => String(item.id) === button.dataset.id);
  if (button.dataset.action === "edit" && record) {
    fillForm(record);
    setStatus("已載入編輯資料");
  }
  if (button.dataset.action === "delete") {
    deletePrescription(button.dataset.id);
  }
});

loadPrescriptions();
