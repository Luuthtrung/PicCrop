/* ==========================================================================
   PicCrop — Giao diện macOS 27 Native, Menu chuột phải, Lưới thu phóng & Ghép ảnh
   ========================================================================== */

(() => {
  const state = {
    platform: "",
    version: "1.0.0",
    author: "Lưu Thành Trung",
    email: "trunglt@co-opbank.vn",
    hasWindowsICloudPhotos: false,
    windowsICloudPhotosDir: null,
    currentFolder: null,
    folderSidebarCollapsed: false,
    documents: [],
    selectedIndex: -1,
    settings: {
      autoCropOnOpen: false,
      cropTolerance: 24,
      saveQuality: 100,
      defaultFolder: null,
      defaultFolderLabel: "",
      inspectorVisibleOnOpen: true,
    },
    mode: "edit", // "edit" | "pdf"
    viewMode: "grid", // "grid" | "single"
    gridTileSize: 190,
    checkedIds: new Set(),
    lastCheckedIdx: -1,
    pdfEmptyExplicit: false,
    pdfSelectedIds: new Set(),
    pdfLastSelectedPos: -1,
    compareOriginal: false,
    zoom: 1,
    panX: 0,
    panY: 0,
    pdf: {
      imagesPerPage: 1,
      pageSize: "A4",
      orientation: "portrait",
      dpi: 200,
      marginMm: 10,
      spacingMm: 5,
      fitMode: "contain",
      autoRotateCell: false,
      drawBorder: false,
      showPageNumbers: false,
      pageIndex: 0,
      totalPages: 0,
      previewDataUrl: null,
    },
    quadCrop: {
      active: false,
      source: "original",
      img: null,
      points: [
        [0.06, 0.06],
        [0.94, 0.06],
        [0.94, 0.94],
        [0.06, 0.94],
      ],
      imgRect: { x: 0, y: 0, w: 0, h: 0 },
      dragType: null,
      dragIndex: -1,
      dragStartPtr: null,
      dragStartPoints: null,
    },
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    dropOverlay: $("dropOverlay"),
    winMenuBar: $("winMenuBar"),
    winMenuDropdown: $("winMenuDropdown"),
    rightInspector: $("rightInspector"),
    btnToggleFolderSidebar: $("btnToggleFolderSidebar"),
    btnToggleInspector: $("btnToggleInspector"),
    folderSidebar: $("folderSidebar"),
    folderTreeBody: $("folderTreeBody"),
    btnRefreshFolder: $("btnRefreshFolder"),
    btnPickBrowseFolder: $("btnPickBrowseFolder"),
    folderBar: $("folderBar"),
    folderBreadcrumb: $("folderBreadcrumb"),
    btnSetDefaultFolder: $("btnSetDefaultFolder"),
    folderCountBadge: $("folderCountBadge"),
    folderEmptyNotice: $("folderEmptyNotice"),
    gridLoadMoreWrap: $("gridLoadMoreWrap"),
    btnGridLoadMore: $("btnGridLoadMore"),
    btnTheme: $("btnTheme"),
    btnEmptyOpen: $("btnEmptyOpen"),
    btnEmptyApplePhotos: $("btnEmptyApplePhotos"),
    lnkGridApplePhotos: $("lnkGridApplePhotos"),
    btnUndo: $("btnUndo"),
    btnRedo: $("btnRedo"),
    btnCompare: $("btnCompare"),
    btnSave: $("btnSave"),
    btnSaveAs: $("btnSaveAs"),
    modeSegmented: $("modeSegmented"),
    emptyState: $("emptyState"),
    gridWrap: $("gridWrap"),
    gridMarquee: $("gridMarquee"),
    photoGrid: $("photoGrid"),
    viewerWrap: $("viewerWrap"),
    singleTopOverlay: $("singleTopOverlay"),
    btnSingleBack: $("btnSingleBack"),
    singleCounter: $("singleCounter"),
    btnSingleZoomOut: $("btnSingleZoomOut"),
    rngSingleZoom: $("rngSingleZoom"),
    btnSingleZoomIn: $("btnSingleZoomIn"),
    btnSingleZoomReset: $("btnSingleZoomReset"),
    btnSinglePrev: $("btnSinglePrev"),
    btnSingleNext: $("btnSingleNext"),
    compareBadge: $("compareBadge"),
    pdfTopPager: $("pdfTopPager"),
    btnPdfPrevPage: $("btnPdfPrevPage"),
    pdfPageLabel: $("pdfPageLabel"),
    btnPdfNextPage: $("btnPdfNextPage"),
    stageImage: $("stageImage"),
    filmstripWrap: $("filmstripWrap"),
    filmstripTrack: $("filmstripTrack"),
    pdfOrderWrap: $("pdfOrderWrap"),
    pdfOrderCount: $("pdfOrderCount"),
    btnPdfRemoveSelected: $("btnPdfRemoveSelected"),
    btnPdfAddImages: $("btnPdfAddImages"),
    pdfOrderTrack: $("pdfOrderTrack"),
    quadCropWrap: $("quadCropWrap"),
    quadCanvas: $("quadCanvas"),
    bottomDock: $("bottomDock"),
    editInspectorBody: $("editInspectorBody"),
    pdfInspectorBody: $("pdfInspectorBody"),
    multiSelectBanner: $("multiSelectBanner"),
    multiSelectText: $("multiSelectText"),
    btnClearChecks: $("btnClearChecks"),
    btnOpenQuadCrop: $("btnOpenQuadCrop"),
    btnAutoCropSmart: $("btnAutoCropSmart"),
    lblAutoCropSmart: $("lblAutoCropSmart"),
    rngTolerance: $("rngTolerance"),
    valTolerance: $("valTolerance"),
    btnRotCW: $("btnRotCW"),
    btnFlipH: $("btnFlipH"),
    btnFlipV: $("btnFlipV"),
    btnDeskew: $("btnDeskew"),
    rngAngle: $("rngAngle"),
    valAngle: $("valAngle"),
    btnApplyAngle: $("btnApplyAngle"),
    btnAutoTune: $("btnAutoTune"),
    btnRemoveBg: $("btnRemoveBg"),
    lblRemoveBg: $("lblRemoveBg"),
    btnResetOriginal: $("btnResetOriginal"),
    rngBright: $("rngBright"),
    rngContrast: $("rngContrast"),
    rngSharp: $("rngSharp"),
    rngSat: $("rngSat"),
    valBright: $("valBright"),
    valContrast: $("valContrast"),
    valSharp: $("valSharp"),
    valSat: $("valSat"),
    btnApplyAdjust: $("btnApplyAdjust"),
    btnResetAdjust: $("btnResetAdjust"),
    pdfLayoutGrid: $("pdfLayoutGrid"),
    selPageSize: $("selPageSize"),
    segOrient: $("segOrient"),
    segDpi: $("segDpi"),
    segFit: $("segFit"),
    rngMargin: $("rngMargin"),
    valMargin: $("valMargin"),
    rngSpacing: $("rngSpacing"),
    valSpacing: $("valSpacing"),
    chkAutoRotateCell: $("chkAutoRotateCell"),
    chkDrawBorder: $("chkDrawBorder"),
    chkPageNumbers: $("chkPageNumbers"),
    btnExportPdf: $("btnExportPdf"),
    statusBar: $("statusBar"),
    statusPathWrap: $("statusPathWrap"),
    statusPath: $("statusPath"),
    statusInfo: $("statusInfo"),
    imgContextMenu: $("imgContextMenu"),
    confirmModalBackdrop: $("confirmModalBackdrop"),
    confirmTitle: $("confirmTitle"),
    confirmMessage: $("confirmMessage"),
    btnConfirmCancel: $("btnConfirmCancel"),
    btnConfirmOk: $("btnConfirmOk"),
    renameModalBackdrop: $("renameModalBackdrop"),
    renameSub: $("renameSub"),
    inpRename: $("inpRename"),
    btnCloseRename: $("btnCloseRename"),
    btnCancelRename: $("btnCancelRename"),
    btnConfirmRename: $("btnConfirmRename"),
    pdfAddModalBackdrop: $("pdfAddModalBackdrop"),
    pdfAddSub: $("pdfAddSub"),
    pdfAddGrid: $("pdfAddGrid"),
    btnClosePdfAdd: $("btnClosePdfAdd"),
    btnPdfAddSelectAll: $("btnPdfAddSelectAll"),
    btnCancelPdfAdd: $("btnCancelPdfAdd"),
    btnConfirmPdfAdd: $("btnConfirmPdfAdd"),
    printToModalBackdrop: $("printToModalBackdrop"),
    printToSub: $("printToSub"),
    btnClosePrintTo: $("btnClosePrintTo"),
    btnCancelPrintTo: $("btnCancelPrintTo"),
    btnPrintDirect: $("btnPrintDirect"),
    btnPrintSavePdf: $("btnPrintSavePdf"),
    aboutModalBackdrop: $("aboutModalBackdrop"),
    aboutTitle: $("aboutTitle"),
    aboutVersion: $("aboutVersion"),
    aboutAuthor: $("aboutAuthor"),
    aboutEmail: $("aboutEmail"),
    btnCloseAbout: $("btnCloseAbout"),
    btnOkAbout: $("btnOkAbout"),
    applePhotosModalBackdrop: $("applePhotosModalBackdrop"),
    applePhotosSub: $("applePhotosSub"),
    appleAlbumsList: $("appleAlbumsList"),
    applePhotosStatus: $("applePhotosStatus"),
    applePhotosGrid: $("applePhotosGrid"),
    applePhotosMoreWrap: $("applePhotosMoreWrap"),
    btnApplePhotosMore: $("btnApplePhotosMore"),
    btnCloseApplePhotos: $("btnCloseApplePhotos"),
    btnCancelApplePhotos: $("btnCancelApplePhotos"),
    btnAppleDeleteAssets: $("btnAppleDeleteAssets"),
    btnAppleAddSelected: $("btnAppleAddSelected"),
    btnAppleOpenSelected: $("btnAppleOpenSelected"),
    printFrame: $("printFrame"),
    toast: $("toast"),
    busyPill: $("busyPill"),
    busyText: $("busyText"),
  };

  let toastTimer = null;
  let dragFromIdx = -1;
  let renameTargetId = null;
  let confirmResolver = null;
  let pdfAddPickedIds = new Set();
  let lastGridFingerprint = "";
  let lastFilmstripFingerprint = "";

  function showToast(msg) {
    if (!msg) return;
    el.toast.textContent = msg;
    el.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 3200);
  }

  function setBusy(busy, text = "Đang xử lý…") {
    el.busyText.textContent = text;
    el.busyPill.classList.toggle("hidden", !busy);
  }

  async function api(path, payload = null, busyLabel = "") {
    if (busyLabel) setBusy(true, busyLabel);
    try {
      const opts =
        payload === null
          ? { method: "GET" }
          : {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            };
      const res = await fetch(path, opts);
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || `Lỗi HTTP ${res.status}`);
      }
      return data;
    } catch (err) {
      showToast(`Lỗi: ${err.message}`);
      throw err;
    } finally {
      if (busyLabel) setBusy(false);
    }
  }

  function currentDoc() {
    if (state.selectedIndex >= 0 && state.selectedIndex < state.documents.length) {
      return state.documents[state.selectedIndex];
    }
    return null;
  }

  function getPdfTargetDocs() {
    if (state.checkedIds.size > 0) {
      return state.documents.filter((d) => state.checkedIds.has(d.id));
    }
    if (state.pdfEmptyExplicit) {
      return [];
    }
    return state.documents;
  }

  function getPdfDocIdsPayload() {
    if (state.checkedIds.size > 0) {
      return state.documents.filter((d) => state.checkedIds.has(d.id)).map((d) => d.id);
    }
    return [];
  }

  function removeIdsFromPdfOrder(idsToRemove) {
    const removeSet = new Set(idsToRemove || []);
    if (!removeSet.size) return;

    // Nếu đang ở chế độ mặc định "chọn tất cả" (checkedIds rỗng), cụ thể hóa sang danh sách hiện tại trước khi bỏ bớt
    if (state.checkedIds.size === 0 && !state.pdfEmptyExplicit) {
      state.documents.forEach((d) => state.checkedIds.add(d.id));
    }

    let removed = 0;
    removeSet.forEach((id) => {
      if (state.checkedIds.delete(id)) removed++;
      state.pdfSelectedIds.delete(id);
    });
    if (!removed) return;

    if (state.checkedIds.size === 0) {
      state.pdfEmptyExplicit = true;
    }

    const remainingTargets = getPdfTargetDocs();
    const totalPages = Math.max(1, Math.ceil(remainingTargets.length / state.pdf.imagesPerPage));
    state.pdf.pageIndex = Math.max(0, Math.min(state.pdf.pageIndex, totalPages - 1));
    state.pdfLastSelectedPos = -1;

    renderAll();
    refreshPdfPreview();
    showToast(
      removed > 1
        ? `Đã xóa ${removed} ảnh khỏi danh sách ghép ảnh.`
        : "Đã xóa 1 ảnh khỏi danh sách ghép ảnh."
    );
  }

  // ------------------------------------------------------------------
  // Menu chuột phải macOS 27 trên hình ảnh
  // ------------------------------------------------------------------

  function hideContextMenu() {
    el.imgContextMenu.classList.add("hidden");
    el.imgContextMenu.innerHTML = "";
  }

  function openImageContextMenu(clientX, clientY, doc, idx) {
    if (!doc) return;
    const isSingle = state.viewMode === "single";
    const multiTarget =
      state.viewMode === "grid" && state.checkedIds.size > 1 && state.checkedIds.has(doc.id);
    const suffix = multiTarget ? ` (${state.checkedIds.size} ảnh)` : "";

    const items = [
      {
        label: isSingle ? "Quay về lưới ảnh" : "Phóng lớn xem riêng",
        shortcut: isSingle ? "Esc" : "Enter",
        action: () => (isSingle ? exitSingleView() : enterSingleView()),
      },
      { sep: true },
      {
        label: "Chỉnh 4 góc (Kính lúp)",
        shortcut: "C",
        action: () => enterQuadCropMode(),
      },
      {
        label: `Crop ảnh tự động${suffix}`,
        shortcut: "⌘T",
        action: () => runEdit("auto_crop_smart", { fromOriginal: true }, "Đang Crop ảnh tự động…"),
      },
      { sep: true },
      {
        label: `Xoay phải 90°${suffix}`,
        shortcut: "R",
        action: () => runEdit("rotate_cw"),
      },
      {
        label: `Lật ngang${suffix}`,
        shortcut: "H",
        action: () => runEdit("flip_h"),
      },
      {
        label: `Lật dọc${suffix}`,
        shortcut: "V",
        action: () => runEdit("flip_v"),
      },
      { sep: true },
      {
        label: doc.autoTuned
          ? `✓ Hủy tối ưu ảnh tự động${suffix}`
          : `Tối ưu ảnh tự động${suffix}`,
        shortcut: "T",
        action: () => runEdit("auto_tune", {}, "Đang tối ưu ảnh…"),
      },
      {
        label: `Xóa nền (Remove Background)${suffix}`,
        action: () =>
          runEdit(
            "remove_bg",
            {},
            multiTarget ? `Đang xóa nền (${state.checkedIds.size} ảnh)…` : "Đang xóa nền…"
          ),
      },
      {
        label:
          doc.activeDocMode === "magic_color"
            ? `✓ Hủy chế độ tài liệu (Màu nét)${suffix}`
            : `Chế độ tài liệu (Màu nét)${suffix}`,
        action: () => runEdit("doc_mode", { mode: "magic_color" }, "Đang xử lý tài liệu…"),
      },
      {
        label: `Khôi phục ảnh gốc${suffix}`,
        action: () => runEdit("reset"),
      },
      { sep: true },
      {
        label: "Đổi tên file ảnh…",
        shortcut: "F2",
        action: () => openRenameModal(doc),
      },
      {
        label: `Save${suffix}`,
        shortcut: state.platform === "darwin" ? "⌘S" : "Ctrl+S",
        action: () => handleSaveOverwrite(),
      },
      {
        label: `Save As…${suffix}`,
        shortcut: state.platform === "darwin" ? "⇧⌘S" : "Ctrl+Shift+S",
        action: () => handleSaveAs(),
      },
      ...(window.webkit?.messageHandlers?.nativeBridge
        ? [
            {
              label: `Lưu vào Apple Photos${suffix}`,
              action: () => saveTargetsToApplePhotos(),
            },
          ]
        : []),
      { sep: true },
      {
        label: multiTarget ? `Chuyển ${state.checkedIds.size} ảnh vào Thùng rác…` : "Chuyển vào Thùng rác…",
        shortcut: "Del",
        danger: true,
        action: () => {
          const targetDocs = multiTarget
            ? state.documents.filter((d) => state.checkedIds.has(d.id))
            : [doc];
          deleteDocsFromComputer(targetDocs);
        },
      },
    ];

    el.imgContextMenu.innerHTML = "";
    items.forEach((it) => {
      if (it.sep) {
        const sep = document.createElement("div");
        sep.className = "ctx-sep";
        el.imgContextMenu.appendChild(sep);
        return;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ctx-item" + (it.danger ? " danger" : "");
      btn.innerHTML = `<span>${escapeHtml(it.label)}</span>${
        it.shortcut ? `<span class="ctx-shortcut">${it.shortcut}</span>` : ""
      }`;
      btn.onclick = (ev) => {
        ev.stopPropagation();
        hideContextMenu();
        it.action();
      };
      el.imgContextMenu.appendChild(btn);
    });

    el.imgContextMenu.classList.remove("hidden");
    const menuRect = el.imgContextMenu.getBoundingClientRect();
    const pad = 10;
    let x = clientX;
    let y = clientY;
    if (x + menuRect.width + pad > window.innerWidth) {
      x = Math.max(pad, window.innerWidth - menuRect.width - pad);
    }
    if (y + menuRect.height + pad > window.innerHeight) {
      y = Math.max(pad, window.innerHeight - menuRect.height - pad);
    }
    el.imgContextMenu.style.left = `${x}px`;
    el.imgContextMenu.style.top = `${y}px`;
  }

  // ------------------------------------------------------------------
  // Hộp thoại Xác nhận & Đổi tên file ảnh
  // ------------------------------------------------------------------

  function showConfirmModal(title, message, okLabel = "Xác nhận", danger = false) {
    el.confirmTitle.textContent = title;
    el.confirmMessage.textContent = message;
    el.btnConfirmOk.textContent = okLabel;
    el.btnConfirmOk.classList.toggle("danger-pill-btn", !!danger);
    el.btnConfirmOk.classList.toggle("accent-pill-btn", !danger);
    el.confirmModalBackdrop.classList.remove("hidden");
    return new Promise((resolve) => {
      confirmResolver = resolve;
    });
  }

  function closeConfirmModal(result) {
    el.confirmModalBackdrop.classList.add("hidden");
    if (confirmResolver) {
      const fn = confirmResolver;
      confirmResolver = null;
      fn(result);
    }
  }

  function openRenameModal(doc) {
    if (!doc) return;
    renameTargetId = doc.id;
    el.renameSub.textContent = doc.filePath
      ? "Sẽ đổi tên trực tiếp file gốc trên ổ đĩa (giữ nguyên phần mở rộng nếu không nhập)."
      : "Nhập tên file mới cho ảnh này.";
    el.inpRename.value = doc.name;
    el.renameModalBackdrop.classList.remove("hidden");
    setTimeout(() => {
      el.inpRename.focus();
      const dotIdx = doc.name.lastIndexOf(".");
      if (dotIdx > 0) {
        el.inpRename.setSelectionRange(0, dotIdx);
      } else {
        el.inpRename.select();
      }
    }, 30);
  }

  function closeRenameModal() {
    el.renameModalBackdrop.classList.add("hidden");
    renameTargetId = null;
  }

  async function submitRename() {
    const newName = el.inpRename.value.trim();
    if (!newName || !renameTargetId) return;
    const targetId = renameTargetId;
    closeRenameModal();
    const data = await api("/api/rename", { id: targetId, newName }, "Đang đổi tên file…");
    applyServerState(data, true);
  }

  function getUnselectedDocsForPdf() {
    if (state.pdfEmptyExplicit && state.checkedIds.size === 0) {
      return state.documents.slice();
    }
    if (state.checkedIds.size === 0) return [];
    return state.documents.filter((d) => !state.checkedIds.has(d.id));
  }

  function openPdfAddModal() {
    const remaining = getUnselectedDocsForPdf();
    if (!remaining.length) {
      showToast("Tất cả ảnh trong mục Chỉnh sửa ảnh đã có trong danh sách ghép ảnh.");
      return;
    }
    pdfAddPickedIds = new Set();
    el.pdfAddSub.textContent = `Còn ${remaining.length} ảnh trong mục Chỉnh sửa ảnh (bấm để chọn nhiều • nhấp đúp ảnh để chọn ngay).`;
    renderPdfAddModalGrid(remaining);
    el.pdfAddModalBackdrop.classList.remove("hidden");
  }

  function closePdfAddModal() {
    el.pdfAddModalBackdrop.classList.add("hidden");
    pdfAddPickedIds.clear();
  }

  function updatePdfAddModalFooter(remaining) {
    const n = pdfAddPickedIds.size;
    el.btnConfirmPdfAdd.disabled = n === 0;
    el.btnConfirmPdfAdd.textContent = n > 0 ? `Thêm ${n} ảnh` : "Thêm vào danh sách";
    const allPicked = n === remaining.length && remaining.length > 0;
    el.btnPdfAddSelectAll.textContent = allPicked ? "Bỏ chọn" : "Chọn tất cả";
    el.btnPdfAddSelectAll.onclick = () => {
      if (allPicked) {
        pdfAddPickedIds.clear();
      } else {
        remaining.forEach((d) => pdfAddPickedIds.add(d.id));
      }
      el.pdfAddGrid.querySelectorAll(".pdf-add-card").forEach((c) => {
        c.classList.toggle("selected", pdfAddPickedIds.has(c.dataset.docId));
      });
      updatePdfAddModalFooter(remaining);
    };
  }

  function renderPdfAddModalGrid(remaining) {
    el.pdfAddGrid.innerHTML = "";
    remaining.forEach((doc) => {
      const picked = pdfAddPickedIds.has(doc.id);
      const card = document.createElement("div");
      card.className = "pdf-add-card" + (picked ? " selected" : "");
      card.dataset.docId = doc.id;
      card.title = `${doc.name} — Nhấp để chọn nhiều • Nhấp đúp để thêm ngay`;
      card.innerHTML = `
        <div class="pdf-order-thumb-box">
          <img src="/api/image/${doc.id}/current?v=${doc.version}&max=300" alt="" draggable="false" loading="lazy" decoding="async" />
        </div>
        <div class="pdf-order-name" title="${escapeHtml(doc.name)}">${escapeHtml(doc.name)}</div>
      `;
      card.addEventListener("click", () => {
        if (pdfAddPickedIds.has(doc.id)) {
          pdfAddPickedIds.delete(doc.id);
        } else {
          pdfAddPickedIds.add(doc.id);
        }
        card.classList.toggle("selected", pdfAddPickedIds.has(doc.id));
        updatePdfAddModalFooter(remaining);
      });
      card.addEventListener("dblclick", (e) => {
        e.preventDefault();
        e.stopPropagation();
        pdfAddPickedIds.add(doc.id);
        confirmPdfAddImages();
      });
      el.pdfAddGrid.appendChild(card);
    });

    updatePdfAddModalFooter(remaining);
  }

  function confirmPdfAddImages() {
    if (!pdfAddPickedIds.size) return;
    const addedCount = pdfAddPickedIds.size;
    state.pdfEmptyExplicit = false;
    pdfAddPickedIds.forEach((id) => state.checkedIds.add(id));
    closePdfAddModal();
    renderAll();
    refreshPdfPreview();
    showToast(`Đã thêm ${addedCount} ảnh vào danh sách ghép ảnh.`);
  }

  // Cho phép menu macOS gọi đổi tên ảnh đang chọn & khôi phục mặc định toàn bộ ứng dụng
  window.__openRenameCurrent = () => {
    const doc = currentDoc();
    if (doc) openRenameModal(doc);
  };

  async function resetAppDefaults() {
    hideContextMenu();
    const ok = await showConfirmModal(
      "Khôi phục mặc định?",
      "Đưa toàn bộ cài đặt (độ nhạy Crop ảnh tự động, cỡ lưới, bố cục ghép ảnh, giao diện Sáng) về mặc định ban đầu?",
      "Khôi phục mặc định"
    );
    if (!ok) return;

    // Đặt lại cài đặt phía server
    const data = await api("/api/settings", {
      autoCropOnOpen: false,
      cropTolerance: 24,
      saveQuality: 100,
      defaultFolder: "",
      defaultFolderLabel: "",
      inspectorVisibleOnOpen: true,
    });
    syncStartupPrefsToNative(true);

    // Đặt lại trạng thái hiển thị, PDF & giao diện phía client
    state.gridTileSize = 190;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.compareOriginal = false;
    state.checkedIds.clear();
    state.lastCheckedIdx = -1;
    state.pdf = {
      imagesPerPage: 1,
      pageSize: "A4",
      orientation: "portrait",
      dpi: 200,
      marginMm: 10,
      spacingMm: 5,
      fitMode: "contain",
      autoRotateCell: false,
      drawBorder: false,
      showPageNumbers: false,
      pageIndex: 0,
      totalPages: 0,
      previewDataUrl: null,
    };

    // Đồng bộ lại các nút chọn PDF trong DOM
    el.selPageSize.value = "A4";
    el.rngMargin.value = 10;
    el.valMargin.textContent = "10 mm";
    el.rngSpacing.value = 5;
    el.valSpacing.textContent = "5 mm";
    el.chkAutoRotateCell.checked = false;
    el.chkDrawBorder.checked = false;
    el.chkPageNumbers.checked = false;
    el.pdfLayoutGrid.querySelectorAll(".layout-card").forEach((c) => {
      c.classList.toggle("active", parseInt(c.dataset.layout, 10) === 1);
    });
    el.segOrient.querySelectorAll(".mini-seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.orient === "portrait");
    });
    el.segDpi.querySelectorAll(".mini-seg-btn").forEach((b) => {
      b.classList.toggle("active", parseInt(b.dataset.dpi, 10) === 200);
    });
    el.segFit.querySelectorAll(".mini-seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.fit === "contain");
    });

    document.documentElement.setAttribute("data-theme", "light");
    if (window.webkit?.messageHandlers?.nativeBridge) {
      window.webkit.messageHandlers.nativeBridge.postMessage({ action: "setTheme", theme: "light" });
    }
    el.rightInspector.classList.remove("collapsed");
    el.btnToggleInspector.classList.add("active");

    applyServerState(data, false);
    showToast("Đã khôi phục toàn bộ cài đặt về mặc định.");
  }

  window.__resetAppDefaults = resetAppDefaults;

  // ------------------------------------------------------------------
  // Cập nhật trạng thái & Hiển thị
  // ------------------------------------------------------------------

  function applyServerState(data, showMessage = true) {
    if (!data || !Array.isArray(data.documents)) return;
    if (data.platform) {
      state.platform = data.platform;
      syncWinMenuBarVisibility();
    }
    if (data.version) state.version = data.version;
    if (data.author) state.author = data.author;
    if (data.email) state.email = data.email;
    if (typeof data.hasWindowsICloudPhotos === "boolean") {
      state.hasWindowsICloudPhotos = data.hasWindowsICloudPhotos;
    }
    if ("windowsICloudPhotosDir" in data) {
      state.windowsICloudPhotosDir = data.windowsICloudPhotosDir || null;
    }
    if ("currentFolder" in data) {
      state.currentFolder = data.currentFolder || null;
    }
    syncCloudButtonsVisibility();
    state.documents = data.documents;
    state.selectedIndex = data.selectedIndex;
    const validIds = new Set(state.documents.map((d) => d.id));
    state.checkedIds = new Set([...state.checkedIds].filter((id) => validIds.has(id)));
    state.pdfSelectedIds = new Set([...state.pdfSelectedIds].filter((id) => validIds.has(id)));
    if (state.checkedIds.size > 0 || state.documents.length === 0) {
      state.pdfEmptyExplicit = false;
    }
    if (data.settings) {
      state.settings = data.settings;
      el.rngTolerance.value = data.settings.cropTolerance;
      el.valTolerance.textContent = data.settings.cropTolerance;
    }
    if (showMessage && data.message) {
      showToast(data.message);
    }
    resetLiveSliders();
    renderAll();
    if (state.mode === "pdf") {
      refreshPdfPreview();
    }
  }

  function resetLiveSliders() {
    el.rngAngle.value = 0;
    el.valAngle.textContent = "0.0°";
    el.rngBright.value = 1;
    el.rngContrast.value = 1;
    el.rngSharp.value = 1;
    el.rngSat.value = 1;
    el.valBright.textContent = "100%";
    el.valContrast.textContent = "100%";
    el.valSharp.textContent = "100%";
    el.valSat.textContent = "100%";
    updateLivePreviewTransform();
  }

  function updateLivePreviewTransform() {
    const angle = parseFloat(el.rngAngle.value) || 0;
    const b = parseFloat(el.rngBright.value) || 1;
    const c = parseFloat(el.rngContrast.value) || 1;
    const s = parseFloat(el.rngSat.value) || 1;
    el.stageImage.style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom}) rotate(${-angle}deg)`;
    el.stageImage.style.filter =
      Math.abs(b - 1) > 0.01 || Math.abs(c - 1) > 0.01 || Math.abs(s - 1) > 0.01
        ? `brightness(${b}) contrast(${c}) saturate(${s})`
        : "none";
  }

  function switchMode(nextMode) {
    if (nextMode === state.mode) return;
    hideContextMenu();
    if (state.quadCrop.active) exitQuadCropMode();
    if (state.mode === "pdf") {
      // Giải phóng ngay chuỗi ảnh xem trước khỏi RAM khi rời chế độ Ghép ảnh
      state.pdf.previewDataUrl = null;
      el.stageImage.removeAttribute("src");
    }
    state.mode = nextMode;
    state.compareOriginal = false;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.pdf.pageIndex = 0;
    renderAll();
    if (nextMode === "pdf") {
      refreshPdfPreview();
    }
  }

  function renderAll() {
    const doc = currentDoc();
    const hasDoc = !!doc;
    const hasAny = state.documents.length > 0;
    const pdfTargets = getPdfTargetDocs();

    el.btnUndo.disabled = !(hasDoc && doc.canUndo);
    el.btnRedo.disabled = !(hasDoc && doc.canRedo);
    el.btnCompare.disabled = !(hasDoc && state.mode === "edit" && state.viewMode === "single" && !state.quadCrop.active);
    el.btnCompare.classList.toggle("active", state.compareOriginal);
    el.btnExportPdf.disabled = pdfTargets.length === 0;

    const gridSelCount = state.checkedIds.size;
    const hasEditTarget = state.viewMode === "single" ? hasDoc : gridSelCount > 0;
    el.btnSave.disabled = !hasEditTarget;
    el.btnSaveAs.disabled = !hasEditTarget;
    const saveMultiTitle = state.viewMode === "grid" && gridSelCount > 1;
    el.btnSave.title = saveMultiTitle
      ? `Lưu ghi đè ${gridSelCount} ảnh đã chọn (⌘S / Ctrl+S)`
      : "Lưu ghi đè lên file gốc (⌘S / Ctrl+S)";
    el.btnSaveAs.title = saveMultiTitle
      ? `Lưu ${gridSelCount} ảnh đã chọn vào thư mục mới (⌘⇧S / Ctrl+Shift+S)`
      : "Lưu thành file mới (⌘⇧S / Ctrl+Shift+S)";
    const editBtns = [
      el.btnAutoCropSmart,
      el.btnRotCW,
      el.btnFlipH,
      el.btnFlipV,
      el.btnDeskew,
      el.rngAngle,
      el.btnApplyAngle,
      el.btnAutoTune,
      el.btnRemoveBg,
      el.btnResetOriginal,
      el.btnApplyAdjust,
      el.btnResetAdjust,
    ];
    editBtns.forEach((b) => (b.disabled = !hasEditTarget));
    el.btnOpenQuadCrop.disabled = !hasDoc || (state.viewMode === "grid" && gridSelCount === 0);
    if (el.lblAutoCropSmart) {
      el.lblAutoCropSmart.textContent =
        state.viewMode === "grid" && gridSelCount > 1
          ? `Crop ảnh tự động (${gridSelCount} ảnh)`
          : "Crop ảnh tự động";
    }
    if (el.lblRemoveBg) {
      el.lblRemoveBg.textContent =
        state.viewMode === "grid" && gridSelCount > 1
          ? `Xóa nền (${gridSelCount} ảnh)`
          : "Xóa nền";
    }
    let activeDocMode = null;
    let isAutoTuned = false;
    if (state.viewMode === "grid" && gridSelCount > 0) {
      const checkedDocs = state.documents.filter((d) => state.checkedIds.has(d.id));
      if (checkedDocs.length > 0 && checkedDocs[0].activeDocMode) {
        const firstMode = checkedDocs[0].activeDocMode;
        if (checkedDocs.every((d) => d.activeDocMode === firstMode)) {
          activeDocMode = firstMode;
        }
      }
      isAutoTuned = checkedDocs.length > 0 && checkedDocs.every((d) => !!d.autoTuned);
    } else if (doc && hasEditTarget) {
      activeDocMode = doc.activeDocMode || null;
      isAutoTuned = !!doc.autoTuned;
    }
    el.btnAutoTune.classList.toggle("active", isAutoTuned);
    el.btnAutoTune.setAttribute("aria-pressed", isAutoTuned ? "true" : "false");
    el.btnAutoTune.title = isAutoTuned
      ? "Bấm thêm lần nữa để hủy tối ưu ảnh tự động"
      : "Bấm để bật tối ưu ảnh tự động";
    document.querySelectorAll(".doc-mode-btn").forEach((b) => {
      b.disabled = !hasEditTarget;
      const isActive = !!activeDocMode && b.dataset.docMode === activeDocMode;
      b.classList.toggle("active", isActive);
      b.setAttribute("aria-pressed", isActive ? "true" : "false");
      b.title = isActive ? "Bấm thêm lần nữa để hủy chế độ tài liệu" : "Bấm để chọn chế độ tài liệu";
    });

    el.modeSegmented.setAttribute("data-active", state.mode);
    el.modeSegmented.querySelectorAll(".seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === state.mode);
    });
    el.editInspectorBody.classList.toggle("hidden", state.mode !== "edit");
    el.pdfInspectorBody.classList.toggle("hidden", state.mode !== "pdf");

    el.multiSelectBanner.classList.toggle("hidden", gridSelCount <= 1);
    el.multiSelectText.textContent = `Đang chọn ${gridSelCount} ảnh — công cụ bên dưới áp dụng cho cả ${gridSelCount} ảnh`;

    renderPhotoGrid();
    renderStage();
    renderBottomDock();
    renderStatusBar();
  }

  function formatFileSize(bytes) {
    if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) return "";
    if (bytes < 1024) return `${Math.round(bytes)} B`;
    if (bytes < 1024 * 1024) {
      const kb = bytes / 1024;
      return `${kb >= 100 ? Math.round(kb) : kb.toFixed(1)} KB`;
    }
    const mb = bytes / (1024 * 1024);
    if (mb < 1024) return `${mb >= 10 ? mb.toFixed(1) : mb.toFixed(2)} MB`;
    return `${(mb / 1024).toFixed(2)} GB`;
  }

  function renderStatusBar() {
    const doc = currentDoc();
    if (!doc) {
      el.statusPath.textContent = "Chưa mở file ảnh nào";
      el.statusPathWrap.classList.remove("copyable");
      el.statusPathWrap.title = "";
      el.statusInfo.textContent = "";
      return;
    }

    el.statusPath.textContent = doc.name || "Không rõ tên";
    el.statusPathWrap.classList.remove("copyable");
    el.statusPathWrap.title = doc.name || "";

    const parts = [];
    const sizeText = formatFileSize(doc.fileSize);
    if (sizeText) parts.push(sizeText);
    if (doc.width > 0 && doc.height > 0) {
      parts.push(`${doc.width} × ${doc.height} px`);
    }
    if (doc.dirty) parts.push("Đã chỉnh sửa");
    if (state.viewMode === "grid" && state.checkedIds.size > 1) {
      parts.push(`Đang chọn ${state.checkedIds.size} ảnh`);
    }
    el.statusInfo.textContent = parts.join(" • ");
  }

  function toggleDocCheck(idx, shiftKey = false) {
    const doc = state.documents[idx];
    if (!doc) return;
    if (shiftKey && state.lastCheckedIdx >= 0 && state.lastCheckedIdx < state.documents.length) {
      const lo = Math.min(state.lastCheckedIdx, idx);
      const hi = Math.max(state.lastCheckedIdx, idx);
      for (let i = lo; i <= hi; i++) {
        state.checkedIds.add(state.documents[i].id);
      }
    } else {
      if (state.checkedIds.has(doc.id)) {
        state.checkedIds.delete(doc.id);
      } else {
        state.checkedIds.add(doc.id);
      }
      state.lastCheckedIdx = idx;
    }
    renderAll();
    if (state.mode === "pdf") {
      state.pdf.pageIndex = 0;
      refreshPdfPreview();
    }
  }

  function selectAllGridChecks() {
    state.pdfEmptyExplicit = false;
    state.documents.forEach((d) => state.checkedIds.add(d.id));
    renderAll();
    if (state.mode === "pdf") {
      state.pdf.pageIndex = 0;
      refreshPdfPreview();
    }
  }

  function clearAllGridChecks() {
    state.pdfEmptyExplicit = false;
    state.checkedIds.clear();
    state.pdfSelectedIds.clear();
    state.lastCheckedIdx = -1;
    renderAll();
    if (state.mode === "pdf") {
      state.pdf.pageIndex = 0;
      refreshPdfPreview();
    }
  }

  async function deleteCheckedDocs() {
    const ids = [...state.checkedIds];
    if (!ids.length) return;
    const data = await api("/api/remove-many", { ids });
    state.checkedIds.clear();
    applyServerState(data, true);
  }

  async function deleteDocsFromComputer(docsOverride = null) {
    hideContextMenu();
    let targets = Array.isArray(docsOverride) ? docsOverride.filter(Boolean) : [];
    if (!targets.length) {
      if (state.viewMode === "single") {
        const cur = currentDoc();
        if (cur) targets = [cur];
      } else if (state.checkedIds.size > 0) {
        targets = state.documents.filter((d) => state.checkedIds.has(d.id));
      } else {
        const cur = currentDoc();
        if (cur) targets = [cur];
      }
    }
    if (!targets.length) return;

    // Ảnh trong thư viện Apple Photos trên macOS -> chuyển vào mục Đã xóa gần đây (PhotoKit tự hỏi xác nhận hệ thống)
    const appleTargets = targets.filter((d) => d.source === "apple_photos" && d.externalId);
    if (appleTargets.length === targets.length && hasNativeApplePhotos()) {
      window.webkit.messageHandlers.nativeBridge.postMessage({
        action: "applePhotosDeleteAssets",
        assetIds: appleTargets.map((d) => d.externalId),
      });
      return;
    }

    const withDisk = targets.filter((d) => !!d.filePath);
    const title = targets.length > 1 ? `Chuyển ${targets.length} file vào Thùng rác?` : "Chuyển file vào Thùng rác?";
    const msg =
      targets.length === 1
        ? withDisk.length
          ? `File "${targets[0].name}" sẽ được chuyển vào Thùng rác (bạn vẫn có thể khôi phục lại trong Thùng rác). Tiếp tục?`
          : `Ảnh "${targets[0].name}" chưa có file gốc trên ổ đĩa, chỉ gỡ khỏi phiên hiện tại. Tiếp tục?`
        : withDisk.length
          ? `${withDisk.length} file ảnh đã chọn sẽ được chuyển vào Thùng rác (bạn vẫn có thể khôi phục lại trong Thùng rác). Tiếp tục?`
          : `${targets.length} ảnh đã chọn chưa có file gốc trên ổ đĩa, chỉ gỡ khỏi phiên hiện tại. Tiếp tục?`;

    const confirmed = await showConfirmModal(title, msg, "Đưa vào Thùng rác", true);
    if (!confirmed) return;

    const ids = targets.map((d) => d.id);
    const data = await api("/api/delete-files", { ids }, "Đang chuyển file vào Thùng rác…");
    ids.forEach((id) => state.checkedIds.delete(id));
    if (data.documents && data.documents.length && state.checkedIds.size === 0) {
      const nextIdx = Math.max(0, Math.min(data.selectedIndex, data.documents.length - 1));
      state.checkedIds.add(data.documents[nextIdx].id);
      state.lastCheckedIdx = nextIdx;
    }
    if (!data.documents || !data.documents.length) {
      state.viewMode = "grid";
    }
    applyServerState(data, true);
  }

  window.__deleteFromComputer = () => deleteDocsFromComputer();

  function getSaveTargetDocs() {
    if (state.viewMode === "grid" && state.checkedIds.size > 0) {
      return state.documents.filter((d) => state.checkedIds.has(d.id));
    }
    const cur = currentDoc();
    return cur ? [cur] : [];
  }

  function renderPhotoGrid() {
    el.photoGrid.style.setProperty("--grid-tile", `${state.gridTileSize}px`);

    // Tái sử dụng DOM khi danh sách & phiên bản ảnh không đổi -> không nạp/giải mã lại ảnh khi chỉ đổi chọn
    const fp = state.documents
      .map((d) => `${d.id}:${d.version}:${d.name}:${d.dirty ? 1 : 0}:${d.width}x${d.height}`)
      .join("|");
    if (fp === lastGridFingerprint && el.photoGrid.children.length === state.documents.length) {
      const cards = el.photoGrid.children;
      for (let i = 0; i < cards.length; i++) {
        const docId = cards[i].dataset.docId;
        cards[i].classList.toggle("selected", !!docId && state.checkedIds.has(docId));
      }
      return;
    }
    lastGridFingerprint = fp;
    el.photoGrid.innerHTML = "";

    state.documents.forEach((doc, idx) => {
      const isSelected = state.checkedIds.has(doc.id);
      const card = document.createElement("div");
      card.className = "photo-card" + (isSelected ? " selected" : "");
      card.dataset.docId = doc.id;
      card.dataset.idx = String(idx);
      card.draggable = true;
      card.title = `${doc.name}${doc.width && doc.height ? ` (${doc.width}×${doc.height})` : ""}`;
      const rawAr = doc.width > 0 && doc.height > 0 ? doc.width / doc.height : 1.3333;
      const clampedAr = Math.max(0.45, Math.min(2.4, rawAr));
      card.style.setProperty("--ar", clampedAr.toFixed(4));
      card.innerHTML = `
        <div class="photo-thumb-box">
          <img class="photo-thumb-img" src="/api/image/${doc.id}/current?v=${doc.version}&max=480" alt="" draggable="false" loading="lazy" decoding="async" />
          ${doc.dirty ? '<span class="photo-dirty-dot" title="Đã chỉnh sửa chưa lưu"></span>' : ""}
        </div>
      `;
      if (!doc.width || !doc.height) {
        const thumbImg = card.querySelector(".photo-thumb-img");
        if (thumbImg) {
          thumbImg.addEventListener("load", () => {
            if (thumbImg.naturalWidth > 0 && thumbImg.naturalHeight > 0) {
              const natAr = Math.max(0.45, Math.min(2.4, thumbImg.naturalWidth / thumbImg.naturalHeight));
              card.style.setProperty("--ar", natAr.toFixed(4));
            }
          });
        }
      }

      // Bấm vào cả hình để chọn kiểu Apple Photos (⌘/Ctrl+Bấm chọn thêm, Shift+Bấm chọn dải)
      card.addEventListener("click", async (e) => {
        e.stopPropagation();

        if (e.shiftKey) {
          const anchor = state.lastCheckedIdx >= 0 ? state.lastCheckedIdx : Math.max(0, state.selectedIndex);
          const lo = Math.min(anchor, idx);
          const hi = Math.max(anchor, idx);
          if (!(e.metaKey || e.ctrlKey)) state.checkedIds.clear();
          for (let i = lo; i <= hi; i++) {
            state.checkedIds.add(state.documents[i].id);
          }
        } else if (e.metaKey || e.ctrlKey) {
          if (state.checkedIds.has(doc.id)) {
            state.checkedIds.delete(doc.id);
          } else {
            state.checkedIds.add(doc.id);
          }
          state.lastCheckedIdx = idx;
        } else {
          state.checkedIds = new Set([doc.id]);
          state.lastCheckedIdx = idx;
        }

        if (idx !== state.selectedIndex) {
          const data = await api("/api/select", { index: idx });
          applyServerState(data, false);
        } else {
          renderAll();
        }
      });

      card.addEventListener("dblclick", async (e) => {
        e.stopPropagation();
        state.checkedIds = new Set([doc.id]);
        state.lastCheckedIdx = idx;
        if (idx !== state.selectedIndex) {
          const data = await api("/api/select", { index: idx });
          applyServerState(data, false);
        }
        enterSingleView(card);
      });

      // Nhấp chuột phải lên ảnh mở menu ngữ cảnh macOS (giữ nguyên nhóm đang chọn nếu ảnh nằm trong nhóm)
      card.addEventListener("contextmenu", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!state.checkedIds.has(doc.id)) {
          state.checkedIds = new Set([doc.id]);
          state.lastCheckedIdx = idx;
        }
        if (idx !== state.selectedIndex) {
          const data = await api("/api/select", { index: idx });
          applyServerState(data, false);
        } else {
          renderAll();
        }
        openImageContextMenu(e.clientX, e.clientY, state.documents[idx] || doc, idx);
      });

      card.addEventListener("dragstart", (e) => {
        dragFromIdx = idx;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(idx));
      });
      card.addEventListener("dragover", (e) => {
        if (dragFromIdx < 0 || dragFromIdx === idx) return;
        e.preventDefault();
        card.classList.add("drag-over");
      });
      card.addEventListener("dragleave", () => card.classList.remove("drag-over"));
      card.addEventListener("drop", async (e) => {
        card.classList.remove("drag-over");
        if (dragFromIdx < 0 || dragFromIdx === idx) return;
        e.preventDefault();
        e.stopPropagation();
        const from = dragFromIdx;
        dragFromIdx = -1;
        const data = await api("/api/reorder", { fromIndex: from, toIndex: idx });
        applyServerState(data, false);
      });
      card.addEventListener("dragend", () => {
        dragFromIdx = -1;
        card.classList.remove("drag-over");
      });

      el.photoGrid.appendChild(card);
    });
  }

  async function enterSingleView(sourceCard = null) {
    const doc = currentDoc();
    if (!doc) return;
    hideContextMenu();

    // Đo tọa độ khung thumbnail trước khi chuyển sang xem đơn để chạy hiệu ứng phóng lớn Apple Photos
    let fromRect = null;
    if (state.viewMode === "grid") {
      const cardEl =
        sourceCard || el.photoGrid.querySelector(`.photo-card[data-doc-id="${CSS.escape(doc.id)}"]`);
      const thumbEl = cardEl?.querySelector(".photo-thumb-img") || cardEl;
      if (thumbEl) {
        const r = thumbEl.getBoundingClientRect();
        if (r.width > 12 && r.height > 12) fromRect = r;
      }
    }

    state.viewMode = "single";
    state.compareOriginal = false;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    renderAll();

    // Hiệu ứng hiện nền + Hero Zoom mượt mà kiểu Apple Photos
    el.viewerWrap.classList.remove("viewer-fade-in");
    void el.viewerWrap.offsetWidth;
    el.viewerWrap.classList.add("viewer-fade-in");

    if (fromRect) {
      requestAnimationFrame(() => {
        const vp = $("stageViewport");
        let toRect = el.stageImage.getBoundingClientRect();
        if ((toRect.width < 24 || toRect.height < 24) && vp) {
          const vpRect = vp.getBoundingClientRect();
          const ar = doc.width > 0 && doc.height > 0 ? doc.width / doc.height : fromRect.width / fromRect.height;
          const maxW = Math.max(80, vpRect.width - 48);
          const maxH = Math.max(80, vpRect.height - 48);
          const estW = maxW / maxH > ar ? maxH * ar : maxW;
          const estH = estW / ar;
          toRect = {
            left: vpRect.left + (vpRect.width - estW) / 2,
            top: vpRect.top + (vpRect.height - estH) / 2,
            width: estW,
            height: estH,
          };
        }
        const dx = fromRect.left + fromRect.width / 2 - (toRect.left + toRect.width / 2);
        const dy = fromRect.top + fromRect.height / 2 - (toRect.top + toRect.height / 2);
        const sc = Math.max(0.14, Math.min(1, fromRect.width / Math.max(1, toRect.width)));
        el.stageImage.classList.add("swiping-live");
        el.stageImage.style.opacity = "0.75";
        el.stageImage.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) scale(${sc.toFixed(4)})`;
        void el.stageImage.offsetWidth;
        el.stageImage.classList.remove("swiping-live");
        el.stageImage.style.opacity = "";
        updateLivePreviewTransform();
      });
    }

    if (doc.source === "apple_photos" && !doc.hydrated) {
      await ensureAppleDocsHydrated([doc]);
    }
  }

  function exitSingleView() {
    if (state.viewMode !== "single") return;
    hideContextMenu();
    const activeDoc = currentDoc();
    state.viewMode = "grid";
    state.compareOriginal = false;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    el.viewerWrap.classList.remove("viewer-fade-in");
    // Giải phóng texture ảnh lớn 1600px khỏi WKWebView khi quay về lưới
    el.stageImage.removeAttribute("src");
    renderAll();
    if (activeDoc) {
      requestAnimationFrame(() => {
        const card = el.photoGrid.querySelector(`.photo-card[data-doc-id="${CSS.escape(activeDoc.id)}"]`);
        if (card) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
    }
  }

  function setGridTileSize(px) {
    state.gridTileSize = Math.max(100, Math.min(420, Math.round(px)));
    el.photoGrid.style.setProperty("--grid-tile", `${state.gridTileSize}px`);
    const rng = $("dockGridZoom");
    if (rng) rng.value = state.gridTileSize;
  }

  function renderSinglePhotoChrome() {
    const isSingle = state.mode === "edit" && state.viewMode === "single" && !state.quadCrop.active && state.documents.length > 0;
    const total = state.documents.length;
    const idx = state.selectedIndex;
    const showFilmstrip = isSingle && total > 1;

    el.viewerWrap.classList.toggle("apple-photos-single", isSingle);
    el.viewerWrap.classList.toggle("no-filmstrip", isSingle && !showFilmstrip);
    el.singleTopOverlay.classList.toggle("hidden", !isSingle);
    el.btnSinglePrev.classList.toggle("hidden", !isSingle || idx <= 0);
    el.btnSingleNext.classList.toggle("hidden", !isSingle || idx >= total - 1);
    el.filmstripWrap.classList.toggle("hidden", !showFilmstrip);

    if (!isSingle) return;

    el.singleCounter.textContent = `${idx + 1} / ${total}`;
    syncSingleZoomUI();

    if (showFilmstrip) {
      const fsFp = state.documents.map((d) => `${d.id}:${d.version}:${d.name}`).join("|");
      if (fsFp === lastFilmstripFingerprint && el.filmstripTrack.children.length === state.documents.length) {
        const items = el.filmstripTrack.children;
        for (let i = 0; i < items.length; i++) {
          items[i].classList.toggle("active", i === idx);
        }
      } else {
        lastFilmstripFingerprint = fsFp;
        el.filmstripTrack.innerHTML = "";
        state.documents.forEach((d, i) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "filmstrip-item" + (i === idx ? " active" : "");
          btn.title = `${i + 1}. ${d.name}`;
          btn.innerHTML = `<img src="/api/image/${d.id}/thumb?v=${d.version}" alt="" draggable="false" loading="lazy" decoding="async" />`;
          btn.onclick = (ev) => {
            ev.stopPropagation();
            if (i !== state.selectedIndex) {
              selectImageByIndex(i, i > state.selectedIndex ? 1 : -1);
            }
          };
          el.filmstripTrack.appendChild(btn);
        });
      }
      const activeBtn = el.filmstripTrack.querySelector(".filmstrip-item.active");
      if (activeBtn) {
        requestAnimationFrame(() => {
          activeBtn.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
        });
      }
    }
  }

  function syncSingleZoomUI() {
    const pct = Math.round(state.zoom * 100);
    if (el.rngSingleZoom) el.rngSingleZoom.value = String(Math.max(50, Math.min(400, pct)));
    if (el.btnSingleZoomReset) el.btnSingleZoomReset.textContent = `${pct}%`;
  }

  function renderPdfOrderStrip() {
    const isPdf = state.mode === "pdf" && state.documents.length > 0;
    el.viewerWrap.classList.toggle("pdf-preview-mode", isPdf);
    el.pdfTopPager.classList.toggle("hidden", !isPdf);

    if (!isPdf) {
      el.pdfOrderWrap.classList.add("hidden");
      return;
    }

    // Chỉ hiển thị đúng các ảnh đã chọn từ mục Chỉnh sửa ảnh (hoặc trống nếu người dùng vừa xóa hết khỏi danh sách ghép)
    const targets = getPdfTargetDocs();
    const targetIdSet = new Set(targets.map((d) => d.id));
    state.pdfSelectedIds = new Set([...state.pdfSelectedIds].filter((id) => targetIdSet.has(id)));

    const totalPages = Math.max(1, state.pdf.totalPages || Math.ceil(targets.length / state.pdf.imagesPerPage));
    const curPage = Math.min(state.pdf.pageIndex, totalPages - 1);
    el.pdfPageLabel.textContent = targets.length ? `Trang ${curPage + 1} / ${totalPages}` : "0 trang";
    el.btnPdfPrevPage.disabled = targets.length === 0 || curPage <= 0;
    el.btnPdfNextPage.disabled = targets.length === 0 || curPage >= totalPages - 1;

    const remaining = getUnselectedDocsForPdf();
    el.pdfOrderWrap.classList.remove("hidden");
    if (el.pdfOrderCount) el.pdfOrderCount.textContent = `${targets.length} ảnh`;
    if (el.btnPdfRemoveSelected) {
      const selCount = state.pdfSelectedIds.size;
      const canRem = selCount > 0 || (targets.length > 0 && currentDoc() && targetIdSet.has(currentDoc().id));
      el.btnPdfRemoveSelected.disabled = !canRem;
      el.btnPdfRemoveSelected.textContent = selCount > 1 ? `Xóa (${selCount})` : "Xóa";
    }
    if (el.btnPdfAddImages) {
      el.btnPdfAddImages.disabled = remaining.length === 0;
      el.btnPdfAddImages.title =
        remaining.length > 0
          ? `Thêm từ ${remaining.length} ảnh còn lại trong mục Chỉnh sửa ảnh`
          : "Tất cả ảnh trong mục Chỉnh sửa ảnh đã có trong danh sách ghép ảnh";
    }
    el.pdfOrderTrack.innerHTML = "";

    const perPage = state.pdf.imagesPerPage;
    const pageStart = curPage * perPage;
    const pageEnd = pageStart + perPage;

    // Ánh xạ doc.id -> chỉ số thực trong state.documents để gọi /api/reorder và /api/select chính xác
    const idToRealIdx = new Map();
    state.documents.forEach((d, idx) => idToRealIdx.set(d.id, idx));

    targets.forEach((doc, pos) => {
      const realIdx = idToRealIdx.get(doc.id);
      const isSelected = state.pdfSelectedIds.size > 0 ? state.pdfSelectedIds.has(doc.id) : realIdx === state.selectedIndex;
      const onCurPage = pos >= pageStart && pos < pageEnd;
      const item = document.createElement("div");
      item.className =
        "pdf-order-item" +
        (isSelected ? " selected" : "") +
        (onCurPage ? " on-page" : "");
      item.draggable = true;
      item.title = `${pos + 1}. ${doc.name} — Kéo thả để sắp xếp • Bấm chọn (⌘/Ctrl+Bấm chọn nhiều) hoặc bấm × để bỏ bớt`;
      item.innerHTML = `
        <div class="pdf-order-thumb-box">
          <img src="/api/image/${doc.id}/current?v=${doc.version}&max=300" alt="" draggable="false" loading="lazy" decoding="async" />
          <span class="pdf-order-num">${pos + 1}</span>
          <button type="button" class="pdf-remove-btn" title="Bỏ ảnh này khỏi danh sách ghép ảnh">✕</button>
          <div class="pdf-order-nudges">
            ${pos > 0 ? '<button type="button" class="pdf-nudge-btn nudge-left" title="Đưa lên trước">‹</button>' : ""}
            ${pos < targets.length - 1 ? '<button type="button" class="pdf-nudge-btn nudge-right" title="Đưa ra sau">›</button>' : ""}
          </div>
        </div>
        <div class="pdf-order-name">${escapeHtml(doc.name)}</div>
      `;

      const btnRem = item.querySelector(".pdf-remove-btn");
      if (btnRem) {
        btnRem.onclick = (e) => {
          e.stopPropagation();
          removeIdsFromPdfOrder([doc.id]);
        };
      }

      // Bấm chọn ảnh trong cột sắp xếp (hỗ trợ ⌘/Ctrl+Bấm, Shift+Bấm để chọn nhiều và bấm "Xóa" bỏ bớt)
      item.addEventListener("click", async (e) => {
        if (e.target.closest(".pdf-nudge-btn") || e.target.closest(".pdf-remove-btn")) return;
        e.stopPropagation();

        if (e.shiftKey && state.pdfLastSelectedPos >= 0 && state.pdfLastSelectedPos < targets.length) {
          const lo = Math.min(state.pdfLastSelectedPos, pos);
          const hi = Math.max(state.pdfLastSelectedPos, pos);
          if (!(e.metaKey || e.ctrlKey)) state.pdfSelectedIds.clear();
          for (let i = lo; i <= hi; i++) state.pdfSelectedIds.add(targets[i].id);
        } else if (e.metaKey || e.ctrlKey) {
          if (state.pdfSelectedIds.has(doc.id)) {
            state.pdfSelectedIds.delete(doc.id);
          } else {
            state.pdfSelectedIds.add(doc.id);
          }
          state.pdfLastSelectedPos = pos;
        } else {
          state.pdfSelectedIds.clear();
          state.pdfSelectedIds.add(doc.id);
          state.pdfLastSelectedPos = pos;
        }

        const targetPage = Math.floor(pos / perPage);
        const pageChanged = targetPage !== state.pdf.pageIndex;
        if (pageChanged) {
          state.pdf.pageIndex = targetPage;
        }
        if (realIdx !== state.selectedIndex) {
          const data = await api("/api/select", { index: realIdx });
          applyServerState(data, false);
        } else if (pageChanged) {
          refreshPdfPreview();
        } else {
          renderAll();
        }
      });

      const btnLeft = item.querySelector(".nudge-left");
      if (btnLeft) {
        btnLeft.onclick = async (e) => {
          e.stopPropagation();
          const prevReal = idToRealIdx.get(targets[pos - 1].id);
          const data = await api("/api/reorder", { fromIndex: realIdx, toIndex: prevReal });
          applyServerState(data, false);
        };
      }
      const btnRight = item.querySelector(".nudge-right");
      if (btnRight) {
        btnRight.onclick = async (e) => {
          e.stopPropagation();
          const nextReal = idToRealIdx.get(targets[pos + 1].id);
          const data = await api("/api/reorder", { fromIndex: realIdx, toIndex: nextReal });
          applyServerState(data, false);
        };
      }

      item.addEventListener("dragstart", (e) => {
        dragFromIdx = realIdx;
        item.classList.add("dragging");
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(realIdx));
      });
      item.addEventListener("dragover", (e) => {
        if (dragFromIdx < 0 || dragFromIdx === realIdx) return;
        e.preventDefault();
        item.classList.add("drag-over");
      });
      item.addEventListener("dragleave", () => item.classList.remove("drag-over"));
      item.addEventListener("drop", async (e) => {
        item.classList.remove("drag-over");
        if (dragFromIdx < 0 || dragFromIdx === realIdx) return;
        e.preventDefault();
        e.stopPropagation();
        const from = dragFromIdx;
        dragFromIdx = -1;
        const data = await api("/api/reorder", { fromIndex: from, toIndex: realIdx });
        applyServerState(data, false);
      });
      item.addEventListener("dragend", () => {
        dragFromIdx = -1;
        item.classList.remove("dragging", "drag-over");
      });

      el.pdfOrderTrack.appendChild(item);
    });

    // Ô "+ Thêm ảnh" ngay trong lưới 2 × n khi còn ảnh ở mục Chỉnh sửa ảnh chưa được ghép
    if (remaining.length > 0) {
      const addTile = document.createElement("button");
      addTile.type = "button";
      addTile.className = "pdf-order-add-tile";
      addTile.title = `Thêm ảnh từ mục Chỉnh sửa ảnh (còn ${remaining.length} ảnh)`;
      addTile.innerHTML = `
        <span class="pdf-order-add-plus">+</span>
        <span>Thêm ảnh</span>
      `;
      addTile.onclick = (e) => {
        e.stopPropagation();
        openPdfAddModal();
      };
      el.pdfOrderTrack.appendChild(addTile);
    }
  }

  function renderStage() {
    const doc = currentDoc();

    // Hiển thị cây thư mục Finder ở chế độ Chỉnh sửa ảnh (ẩn khi ở Ghép ảnh để nhường chỗ cho cột Thứ tự ghép ảnh)
    syncFolderSidebarVisibility();
    renderFolderBreadcrumb();

    if (!state.documents.length) {
      if (state.currentFolder && state.mode === "edit") {
        el.emptyState.classList.add("hidden");
        el.gridWrap.classList.remove("hidden");
        el.folderEmptyNotice.classList.remove("hidden");
        el.viewerWrap.classList.add("hidden");
        el.quadCropWrap.classList.add("hidden");
        el.bottomDock.classList.add("hidden");
        el.stageImage.removeAttribute("src");
        renderSinglePhotoChrome();
        renderPdfOrderStrip();
        return;
      }
      el.emptyState.classList.remove("hidden");
      el.gridWrap.classList.add("hidden");
      el.folderEmptyNotice.classList.add("hidden");
      el.viewerWrap.classList.add("hidden");
      el.quadCropWrap.classList.add("hidden");
      el.bottomDock.classList.add("hidden");
      el.stageImage.removeAttribute("src");
      renderSinglePhotoChrome();
      renderPdfOrderStrip();
      return;
    }

    el.emptyState.classList.add("hidden");
    el.folderEmptyNotice.classList.add("hidden");

    if (state.quadCrop.active && state.mode === "edit") {
      el.gridWrap.classList.add("hidden");
      el.viewerWrap.classList.add("hidden");
      el.quadCropWrap.classList.remove("hidden");
      el.bottomDock.classList.remove("hidden");
      renderSinglePhotoChrome();
      renderPdfOrderStrip();
      drawQuadCanvas();
      return;
    }

    el.quadCropWrap.classList.add("hidden");

    if (state.mode === "pdf") {
      el.gridWrap.classList.add("hidden");
      el.viewerWrap.classList.remove("hidden");
      el.bottomDock.classList.add("hidden");
      el.compareBadge.classList.add("hidden");
      renderSinglePhotoChrome();
      renderPdfOrderStrip();
      if (state.pdf.previewDataUrl) {
        el.stageImage.src = state.pdf.previewDataUrl;
      }
      el.stageImage.style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom})`;
      el.stageImage.style.filter = "none";
      return;
    }

    if (state.viewMode === "grid") {
      el.viewerWrap.classList.add("hidden");
      el.gridWrap.classList.remove("hidden");
      el.bottomDock.classList.remove("hidden");
      el.stageImage.removeAttribute("src");
      renderSinglePhotoChrome();
      renderPdfOrderStrip();
      return;
    }

    // Chế độ xem đơn kiểu Apple Photos: ẩn bottomDock vì đã có thanh trên cùng + dải Filmstrip dưới đáy
    el.gridWrap.classList.add("hidden");
    el.viewerWrap.classList.remove("hidden");
    el.bottomDock.classList.add("hidden");
    renderSinglePhotoChrome();
    renderPdfOrderStrip();
    if (doc) {
      el.compareBadge.classList.toggle("hidden", !state.compareOriginal);
      const kind = state.compareOriginal ? "original" : "current";
      const nextSrc = `/api/image/${doc.id}/${kind}?v=${doc.version}&max=1600`;
      if (el.stageImage.getAttribute("src") !== nextSrc) {
        el.stageImage.src = nextSrc;
      }
      updateLivePreviewTransform();
    }
  }

  // Thanh Dock nổi gọn tối giản — không lặp lại các công cụ đã có ở bảng công cụ bên phải
  function renderBottomDock() {
    if (!state.documents.length) {
      el.bottomDock.innerHTML = "";
      return;
    }

    if (state.quadCrop.active && state.mode === "edit") {
      el.bottomDock.innerHTML = `
        <button class="pill-btn" id="dockAutoDetect">Tự nhận 4 góc</button>
        <button class="pill-btn" id="dockFullQuad">Toàn ảnh</button>
        <span class="capsule-sep"></span>
        <button class="pill-btn" id="dockCancelQuad">Hủy</button>
        <button class="accent-pill-btn" id="dockApplyQuad">Áp dụng cắt</button>
      `;
      $("dockAutoDetect").onclick = () => detectQuadForEditor(true);
      $("dockFullQuad").onclick = () => {
        state.quadCrop.points = [[0, 0], [1, 0], [1, 1], [0, 1]];
        drawQuadCanvas();
      };
      $("dockCancelQuad").onclick = exitQuadCropMode;
      $("dockApplyQuad").onclick = applyQuadCrop;
      return;
    }

    if (state.mode === "pdf") {
      el.bottomDock.innerHTML = "";
      return;
    }

    // Chế độ Lưới ảnh: hiển thị thanh chọn nhiều khi chọn >= 2 ảnh, còn lại hiện điều khiển lưới gọn
    if (state.viewMode === "grid") {
      const checkedCount = state.checkedIds.size;
      if (checkedCount > 1) {
        const allChecked = checkedCount === state.documents.length;
        el.bottomDock.innerHTML = `
          <span class="pill-meta" style="padding:0 8px;font-weight:500;color:var(--accent)">Đã chọn ${checkedCount} ảnh</span>
          <button class="pill-btn" id="dockToggleAllChecks">${allChecked ? "Bỏ chọn" : "Chọn hết"}</button>
          <span class="capsule-sep"></span>
          <button class="danger-pill-btn" id="dockDeleteChecked">Chuyển vào Thùng rác (${checkedCount})</button>
        `;
        $("dockToggleAllChecks").onclick = () => (allChecked ? clearAllGridChecks() : selectAllGridChecks());
        $("dockDeleteChecked").onclick = () => deleteDocsFromComputer();
        return;
      }

      el.bottomDock.innerHTML = `
        <span class="pill-meta" style="padding:0 8px;font-weight:400;color:var(--text-primary)">${state.documents.length} ảnh</span>
        <button class="pill-btn" id="dockSelectAll" title="Chọn tất cả ảnh (⌘A / Ctrl+A)">Chọn hết</button>
        <span class="capsule-sep"></span>
        <button class="icon-btn" id="dockGridSmaller" title="Thu nhỏ lưới">−</button>
        <input id="dockGridZoom" type="range" min="100" max="420" value="${state.gridTileSize}" class="mac-slider dock-zoom-slider" title="Thu phóng kích thước lưới ảnh" />
        <button class="icon-btn" id="dockGridLarger" title="Phóng to lưới">+</button>
        <span class="capsule-sep"></span>
        <button class="pill-btn" id="dockOpenSingle">Phóng lớn</button>
      `;
      $("dockSelectAll").onclick = selectAllGridChecks;
      $("dockGridSmaller").onclick = () => setGridTileSize(state.gridTileSize - 36);
      $("dockGridLarger").onclick = () => setGridTileSize(state.gridTileSize + 36);
      $("dockGridZoom").oninput = (e) => setGridTileSize(parseInt(e.target.value, 10));
      $("dockOpenSingle").onclick = enterSingleView;
      return;
    }

    // Chế độ xem đơn kiểu Apple Photos dùng thanh điều khiển nổi trên cùng & dải Filmstrip riêng
    el.bottomDock.innerHTML = "";
  }

  function playStageSwipeEffect(className) {
    const img = el.stageImage;
    if (!img) return;
    img.classList.remove("swipe-in-next", "swipe-in-prev", "swipe-bounce-left", "swipe-bounce-right");
    // Force reflow để animation chạy lại mượt mà khi vuốt liên tiếp
    void img.offsetWidth;
    img.classList.add(className);
  }

  async function selectImageByIndex(nextIdx, animateDir = 0) {
    if (nextIdx < 0 || nextIdx >= state.documents.length) {
      if (animateDir !== 0 && state.viewMode === "single") {
        playStageSwipeEffect(animateDir > 0 ? "swipe-bounce-left" : "swipe-bounce-right");
      }
      return;
    }
    const data = await api("/api/select", { index: nextIdx });
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.compareOriginal = false;
    if (data.documents && data.documents[nextIdx]) {
      state.checkedIds = new Set([data.documents[nextIdx].id]);
      state.lastCheckedIdx = nextIdx;
    }
    applyServerState(data, false);
    if (state.viewMode === "single" && currentDoc() && currentDoc().source === "apple_photos" && !currentDoc().hydrated) {
      await ensureAppleDocsHydrated([currentDoc()]);
    }
    if (animateDir !== 0 && state.viewMode === "single") {
      playStageSwipeEffect(animateDir > 0 ? "swipe-in-next" : "swipe-in-prev");
    }
  }

  async function stepSelectedImage(delta, animateSwipe = false) {
    await selectImageByIndex(state.selectedIndex + delta, animateSwipe ? delta : 0);
  }

  function setZoom(nextZoom) {
    state.zoom = Math.max(0.5, Math.min(4.0, nextZoom));
    if (state.zoom <= 1.01) {
      state.panX = 0;
      state.panY = 0;
    }
    updateLivePreviewTransform();
    syncSingleZoomUI();
  }

  function adjustZoom(factor) {
    setZoom(state.zoom * factor);
  }

  function escapeHtml(str) {
    return str.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // ------------------------------------------------------------------
  // Trình chỉnh 4 góc có kính lúp phóng đại 2.5×
  // ------------------------------------------------------------------

  async function enterQuadCropMode() {
    let doc = currentDoc();
    if (!doc) return;
    hideContextMenu();
    if (doc.source === "apple_photos" && !doc.hydrated) {
      await ensureAppleDocsHydrated([doc]);
      doc = currentDoc();
      if (!doc) return;
    }
    state.compareOriginal = false;
    state.quadCrop.active = true;
    state.quadCrop.source = "original";

    setBusy(true, "Đang nhận diện 4 góc tài liệu…");
    try {
      const imgObj = new Image();
      const loadPromise = new Promise((resolve, reject) => {
        imgObj.onload = () => resolve();
        imgObj.onerror = () => reject(new Error("Không tải được ảnh gốc"));
      });
      imgObj.src = `/api/image/${doc.id}/original?max=2000&t=${Date.now()}`;

      const detectPromise = api("/api/detect-corners", { source: "original" });
      const [, det] = await Promise.all([loadPromise, detectPromise]);

      state.quadCrop.img = imgObj;
      state.quadCrop.points = det.quad.map((p) => [p[0], p[1]]);
      renderAll();
      if (det.detected) {
        showToast(`Đã tự động bắt 4 góc (${Math.round(det.confidence * 100)}%) — kéo chấm tròn để tinh chỉnh.`);
      } else {
        showToast("Kéo 4 chấm tròn vào 4 góc tờ tài liệu rồi nhấn Áp dụng cắt.");
      }
    } catch (_) {
      state.quadCrop.active = false;
      renderAll();
    } finally {
      setBusy(false);
    }
  }

  async function detectQuadForEditor(toastResult = false) {
    const det = await api("/api/detect-corners", { source: state.quadCrop.source }, "Đang nhận diện 4 góc…");
    state.quadCrop.points = det.quad.map((p) => [p[0], p[1]]);
    drawQuadCanvas();
    if (toastResult) {
      showToast(det.detected ? "Đã tự động đặt lại 4 góc tài liệu." : "Không tìm thấy cạnh rõ rệt, hãy kéo 4 góc thủ công.");
    }
  }

  function exitQuadCropMode() {
    state.quadCrop.active = false;
    state.quadCrop.dragType = null;
    state.quadCrop.img = null;
    renderAll();
  }

  async function applyQuadCrop() {
    if (!state.quadCrop.active) return;
    const data = await api(
      "/api/apply-quad-crop",
      { quad: state.quadCrop.points, source: state.quadCrop.source },
      "Đang nắn phẳng 4 góc…"
    );
    state.quadCrop.active = false;
    state.quadCrop.dragType = null;
    state.quadCrop.img = null;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    applyServerState(data, true);
  }

  function drawQuadCanvas() {
    const canvas = el.quadCanvas;
    const img = state.quadCrop.img;
    if (!canvas || !img) return;

    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const cw = Math.max(100, Math.round(rect.width));
    const ch = Math.max(100, Math.round(rect.height));
    if (canvas.width !== Math.round(cw * dpr) || canvas.height !== Math.round(ch * dpr)) {
      canvas.width = Math.round(cw * dpr);
      canvas.height = Math.round(ch * dpr);
    }

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);

    const pad = 28;
    const scale = Math.min((cw - pad * 2) / img.naturalWidth, (ch - pad * 2) / img.naturalHeight);
    const dw = img.naturalWidth * scale;
    const dh = img.naturalHeight * scale;
    const dx = (cw - dw) / 2;
    const dy = (ch - dh) / 2;
    state.quadCrop.imgRect = { x: dx, y: dy, w: dw, h: dh };

    ctx.save();
    ctx.shadowColor = "rgba(15, 23, 42, 0.25)";
    ctx.shadowBlur = 28;
    ctx.shadowOffsetY = 10;
    ctx.drawImage(img, dx, dy, dw, dh);
    ctx.restore();

    const pts = state.quadCrop.points.map(([nx, ny]) => [dx + nx * dw, dy + ny * dh]);

    ctx.save();
    ctx.beginPath();
    ctx.rect(dx, dy, dw, dh);
    ctx.moveTo(pts[0][0], pts[0][1]);
    ctx.lineTo(pts[1][0], pts[1][1]);
    ctx.lineTo(pts[2][0], pts[2][1]);
    ctx.lineTo(pts[3][0], pts[3][1]);
    ctx.closePath();
    ctx.fillStyle = "rgba(10, 12, 18, 0.52)";
    ctx.fill("evenodd");
    ctx.restore();

    ctx.save();
    ctx.strokeStyle = "rgba(255, 255, 255, 0.42)";
    ctx.lineWidth = 1;
    for (const t of [1 / 3, 2 / 3]) {
      const topPt = lerpPt(pts[0], pts[1], t);
      const botPt = lerpPt(pts[3], pts[2], t);
      ctx.beginPath();
      ctx.moveTo(topPt[0], topPt[1]);
      ctx.lineTo(botPt[0], botPt[1]);
      ctx.stroke();

      const leftPt = lerpPt(pts[0], pts[3], t);
      const rightPt = lerpPt(pts[1], pts[2], t);
      ctx.beginPath();
      ctx.moveTo(leftPt[0], leftPt[1]);
      ctx.lineTo(rightPt[0], rightPt[1]);
      ctx.stroke();
    }
    ctx.restore();

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < 4; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.closePath();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 3.2;
    ctx.stroke();
    ctx.strokeStyle = "#007aff";
    ctx.lineWidth = 1.8;
    ctx.stroke();
    ctx.restore();

    for (let i = 0; i < 4; i++) {
      const p0 = pts[i];
      const p1 = pts[(i + 1) % 4];
      const mx = (p0[0] + p1[0]) / 2;
      const my = (p0[1] + p1[1]) / 2;
      ctx.save();
      ctx.beginPath();
      ctx.arc(mx, my, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(255, 255, 255, 0.92)";
      ctx.fill();
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = "#007aff";
      ctx.stroke();
      ctx.restore();
    }

    pts.forEach(([px, py], i) => {
      const isDragging = state.quadCrop.dragType === "corner" && state.quadCrop.dragIndex === i;
      const r = isDragging ? 13 : 11;
      ctx.save();
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fillStyle = isDragging ? "#007aff" : "rgba(255, 255, 255, 0.96)";
      ctx.shadowColor = "rgba(0, 0, 0, 0.28)";
      ctx.shadowBlur = 10;
      ctx.fill();
      ctx.lineWidth = 2.6;
      ctx.strokeStyle = isDragging ? "#ffffff" : "#007aff";
      ctx.stroke();
      ctx.restore();
    });

    if (state.quadCrop.dragType === "corner" && state.quadCrop.dragIndex >= 0) {
      const idx = state.quadCrop.dragIndex;
      const [nx, ny] = state.quadCrop.points[idx];
      const [cx, cy] = pts[idx];

      // Đường căn ngang & dọc mảnh xuyên suốt ảnh qua góc đang kéo để gióng thẳng hàng
      ctx.save();
      ctx.strokeStyle = "rgba(0, 122, 255, 0.55)";
      ctx.lineWidth = 1;
      ctx.setLineDash([5, 4]);
      ctx.beginPath();
      ctx.moveTo(dx, cy);
      ctx.lineTo(dx + dw, cy);
      ctx.moveTo(cx, dy);
      ctx.lineTo(cx, dy + dh);
      ctx.stroke();
      ctx.restore();

      const loupeR = 66;
      const zoomFactor = 2.6;

      let lx = cx;
      let ly = cy - loupeR - 30;
      if (ly - loupeR < 10) ly = cy + loupeR + 30;
      lx = Math.max(loupeR + 10, Math.min(cw - loupeR - 10, lx));
      ly = Math.max(loupeR + 10, Math.min(ch - loupeR - 10, ly));

      ctx.save();
      ctx.shadowColor = "rgba(15, 23, 42, 0.35)";
      ctx.shadowBlur = 22;
      ctx.shadowOffsetY = 8;
      ctx.beginPath();
      ctx.arc(lx, ly, loupeR, 0, Math.PI * 2);
      ctx.fillStyle = "#111318";
      ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.beginPath();
      ctx.arc(lx, ly, loupeR, 0, Math.PI * 2);
      ctx.clip();

      const srcX = nx * img.naturalWidth;
      const srcY = ny * img.naturalHeight;
      const sampleR = loupeR / scale / zoomFactor;
      ctx.drawImage(
        img,
        srcX - sampleR,
        srcY - sampleR,
        sampleR * 2,
        sampleR * 2,
        lx - loupeR,
        ly - loupeR,
        loupeR * 2,
        loupeR * 2
      );

      // Đường căn ngang và dọc toàn phần xuyên suốt kính lúp (2 lớp trắng + xanh để luôn rõ trên mọi nền)
      ctx.strokeStyle = "rgba(255, 255, 255, 0.72)";
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.moveTo(lx - loupeR, ly);
      ctx.lineTo(lx + loupeR, ly);
      ctx.moveTo(lx, ly - loupeR);
      ctx.lineTo(lx, ly + loupeR);
      ctx.stroke();

      ctx.strokeStyle = "rgba(0, 122, 255, 0.96)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(lx - loupeR, ly);
      ctx.lineTo(lx + loupeR, ly);
      ctx.moveTo(lx, ly - loupeR);
      ctx.lineTo(lx, ly + loupeR);
      ctx.stroke();

      // Vạch chia tỷ lệ nhỏ dọc 2 trục ngang/dọc giúp căn thẳng mép giấy chính xác
      ctx.strokeStyle = "rgba(0, 122, 255, 0.75)";
      ctx.lineWidth = 1;
      for (const off of [-42, -24, 24, 42]) {
        ctx.beginPath();
        ctx.moveTo(lx + off, ly - 4);
        ctx.lineTo(lx + off, ly + 4);
        ctx.moveTo(lx - 4, ly + off);
        ctx.lineTo(lx + 4, ly + off);
        ctx.stroke();
      }

      // Điểm tâm giao nhau
      ctx.beginPath();
      ctx.arc(lx, ly, 3.2, 0, Math.PI * 2);
      ctx.fillStyle = "#ffffff";
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = "#007aff";
      ctx.stroke();
      ctx.restore();

      ctx.save();
      ctx.beginPath();
      ctx.arc(lx, ly, loupeR, 0, Math.PI * 2);
      ctx.lineWidth = 3;
      ctx.strokeStyle = "#ffffff";
      ctx.stroke();
      ctx.lineWidth = 1.2;
      ctx.strokeStyle = "rgba(0, 122, 255, 0.85)";
      ctx.stroke();
      ctx.restore();
    }
  }

  function lerpPt(a, b, t) {
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  }

  function setupQuadCanvasEvents() {
    const canvas = el.quadCanvas;
    const getCanvasPos = (ev) => {
      const r = canvas.getBoundingClientRect();
      return [ev.clientX - r.left, ev.clientY - r.top];
    };

    canvas.addEventListener("pointerdown", (ev) => {
      if (!state.quadCrop.active) return;
      const [px, py] = getCanvasPos(ev);
      const { x, y, w, h } = state.quadCrop.imgRect;
      const pts = state.quadCrop.points.map(([nx, ny]) => [x + nx * w, y + ny * h]);

      for (let i = 0; i < 4; i++) {
        if (Math.hypot(px - pts[i][0], py - pts[i][1]) <= 22) {
          state.quadCrop.dragType = "corner";
          state.quadCrop.dragIndex = i;
          canvas.setPointerCapture(ev.pointerId);
          drawQuadCanvas();
          return;
        }
      }

      for (let i = 0; i < 4; i++) {
        const mx = (pts[i][0] + pts[(i + 1) % 4][0]) / 2;
        const my = (pts[i][1] + pts[(i + 1) % 4][1]) / 2;
        if (Math.hypot(px - mx, py - my) <= 18) {
          state.quadCrop.dragType = "edge";
          state.quadCrop.dragIndex = i;
          state.quadCrop.dragStartPtr = [px, py];
          state.quadCrop.dragStartPoints = state.quadCrop.points.map((p) => [p[0], p[1]]);
          canvas.setPointerCapture(ev.pointerId);
          drawQuadCanvas();
          return;
        }
      }
    });

    canvas.addEventListener("pointermove", (ev) => {
      if (!state.quadCrop.active || !state.quadCrop.dragType) return;
      const [px, py] = getCanvasPos(ev);
      const { x, y, w, h } = state.quadCrop.imgRect;

      if (state.quadCrop.dragType === "corner") {
        const nx = Math.max(0, Math.min(1, (px - x) / Math.max(1, w)));
        const ny = Math.max(0, Math.min(1, (py - y) / Math.max(1, h)));
        state.quadCrop.points[state.quadCrop.dragIndex] = [nx, ny];
      } else if (state.quadCrop.dragType === "edge") {
        const i = state.quadCrop.dragIndex;
        const j = (i + 1) % 4;
        const dxN = (px - state.quadCrop.dragStartPtr[0]) / Math.max(1, w);
        const dyN = (py - state.quadCrop.dragStartPtr[1]) / Math.max(1, h);
        const base = state.quadCrop.dragStartPoints;
        state.quadCrop.points[i] = [
          Math.max(0, Math.min(1, base[i][0] + dxN)),
          Math.max(0, Math.min(1, base[i][1] + dyN)),
        ];
        state.quadCrop.points[j] = [
          Math.max(0, Math.min(1, base[j][0] + dxN)),
          Math.max(0, Math.min(1, base[j][1] + dyN)),
        ];
      }
      drawQuadCanvas();
    });

    const endDrag = () => {
      if (!state.quadCrop.dragType) return;
      state.quadCrop.dragType = null;
      state.quadCrop.dragIndex = -1;
      drawQuadCanvas();
    };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);

    window.addEventListener("resize", () => {
      if (state.quadCrop.active) drawQuadCanvas();
    });
  }

  // ------------------------------------------------------------------
  // Các thao tác Chỉnh sửa, Lưu & Ghép ảnh / Print to ...
  // ------------------------------------------------------------------

  async function runEdit(op, extra = {}, busyText = "") {
    if (state.quadCrop.active) exitQuadCropMode();
    state.compareOriginal = false;
    const targetIds = state.viewMode === "grid" && state.checkedIds.size > 0 ? [...state.checkedIds] : [];
    const targetDocs = targetIds.length
      ? state.documents.filter((d) => targetIds.includes(d.id))
      : currentDoc()
        ? [currentDoc()]
        : [];
    await ensureAppleDocsHydrated(targetDocs);
    const data = await api("/api/edit", { op, targetIds, ...extra }, busyText);
    applyServerState(data, true);
  }

  async function handleSaveOverwrite() {
    const targets = getSaveTargetDocs();
    if (!targets.length) return;
    await ensureAppleDocsHydrated(targets);

    // Ảnh từ Apple Photos trên macOS -> hỏi lưu trực tiếp vào thư viện Apple Photos
    const allApple = targets.every((d) => d.source === "apple_photos" && !d.filePath);
    if (allApple && window.webkit?.messageHandlers?.nativeBridge) {
      const ok = await showConfirmModal(
        targets.length > 1 ? `Lưu ${targets.length} ảnh vào Apple Photos?` : "Lưu vào Apple Photos?",
        targets.length > 1
          ? `Lưu ${targets.length} ảnh đã chỉnh sửa vào thư viện Apple Photos của bạn? (Hoặc dùng Save As để lưu thành file trên máy tính).`
          : `Lưu ảnh "${targets[0].name}" đã chỉnh sửa vào thư viện Apple Photos? (Hoặc dùng Save As để lưu thành file trên máy tính).`,
        "Lưu vào Apple Photos"
      );
      if (!ok) return;
      await saveTargetsToApplePhotos();
      return;
    }

    const withPath = targets.filter((d) => !!d.filePath);
    if (targets.length === 1) {
      const doc = targets[0];
      if (!doc.filePath) {
        await handleSaveAs();
        return;
      }
      const confirmed = await showConfirmModal(
        "Xác nhận lưu ghi đè?",
        `Lưu đè trực tiếp lên file gốc "${doc.name}" (chất lượng 100%)? Thao tác này sẽ cập nhật file trên ổ đĩa của bạn.`,
        "Lưu ghi đè"
      );
      if (!confirmed) return;
      const data = await api("/api/save", { targetIds: [doc.id] }, "Đang lưu ảnh…");
      applyServerState(data, true);
      return;
    }

    if (withPath.length === 0) {
      await handleSaveAs();
      return;
    }

    const confirmed = await showConfirmModal(
      `Xác nhận lưu ghi đè ${targets.length} ảnh?`,
      `Lưu đè trực tiếp lên file gốc của ${withPath.length} ảnh đã chọn (chất lượng 100%).${
        withPath.length < targets.length ? " Các ảnh chưa có file gốc sẽ hỏi thư mục lưu." : ""
      }`,
      `Lưu ${targets.length} ảnh`
    );
    if (!confirmed) return;
    const data = await api(
      "/api/save",
      { targetIds: targets.map((d) => d.id) },
      `Đang lưu ${targets.length} ảnh đã chọn…`
    );
    applyServerState(data, true);
  }

  async function handleSaveAs() {
    const targets = getSaveTargetDocs();
    if (!targets.length) return;
    await ensureAppleDocsHydrated(targets);
    const label =
      targets.length > 1 ? `Đang lưu ${targets.length} ảnh vào thư mục mới…` : "Đang lưu file mới…";
    const data = await api("/api/save-as", { targetIds: targets.map((d) => d.id) }, label);
    applyServerState(data, true);
  }

  async function refreshPdfPreview() {
    const targets = getPdfTargetDocs();
    if (!targets.length) {
      state.pdf.previewDataUrl = null;
      state.pdf.totalPages = 0;
      renderAll();
      return;
    }
    // Tự động nạp ảnh gốc cho đúng các ảnh nằm trên trang xem trước hiện tại nếu đang ở Apple Photos
    const pStart = state.pdf.pageIndex * state.pdf.imagesPerPage;
    await ensureAppleDocsHydrated(targets.slice(pStart, pStart + state.pdf.imagesPerPage));
    const res = await api("/api/pdf/preview", {
      docIds: getPdfDocIdsPayload(),
      imagesPerPage: state.pdf.imagesPerPage,
      pageSize: state.pdf.pageSize,
      orientation: state.pdf.orientation,
      dpi: state.pdf.dpi,
      marginMm: state.pdf.marginMm,
      spacingMm: state.pdf.spacingMm,
      fitMode: state.pdf.fitMode,
      autoRotateCell: state.pdf.autoRotateCell,
      drawBorder: state.pdf.drawBorder,
      showPageNumbers: state.pdf.showPageNumbers,
      pageIndex: state.pdf.pageIndex,
    });
    state.pdf.totalPages = res.totalPages;
    state.pdf.pageIndex = res.pageIndex;
    state.pdf.previewDataUrl = res.imageDataUrl;
    renderAll();
  }

  function selectPdfLayout(n) {
    state.pdf.imagesPerPage = n;
    state.pdf.pageIndex = 0;
    el.pdfLayoutGrid.querySelectorAll(".layout-card").forEach((c) => {
      c.classList.toggle("active", parseInt(c.dataset.layout, 10) === n);
    });
    if (state.mode === "pdf") refreshPdfPreview();
  }

  function buildPdfLayoutPayload() {
    return {
      docIds: getPdfDocIdsPayload(),
      imagesPerPage: state.pdf.imagesPerPage,
      pageSize: state.pdf.pageSize,
      orientation: state.pdf.orientation,
      dpi: state.pdf.dpi,
      marginMm: state.pdf.marginMm,
      spacingMm: state.pdf.spacingMm,
      fitMode: state.pdf.fitMode,
      autoRotateCell: state.pdf.autoRotateCell,
      drawBorder: state.pdf.drawBorder,
      showPageNumbers: state.pdf.showPageNumbers,
    };
  }

  function openPrintToModal() {
    const targets = getPdfTargetDocs();
    if (!targets.length) {
      showToast("Hãy mở hoặc thêm ít nhất 1 ảnh trước khi in hoặc lưu PDF.");
      return;
    }
    const pages = Math.max(1, Math.ceil(targets.length / state.pdf.imagesPerPage));
    const orientLabel = state.pdf.orientation === "landscape" ? "ngang" : "dọc";
    el.printToSub.textContent = `${targets.length} ảnh • ${pages} trang ${state.pdf.pageSize} ${orientLabel} (${state.pdf.dpi} DPI)`;
    el.printToModalBackdrop.classList.remove("hidden");
  }

  function closePrintToModal() {
    el.printToModalBackdrop.classList.add("hidden");
  }

  async function runExportPdfWithPath(outputPath = null) {
    const targets = getPdfTargetDocs();
    if (!targets.length) {
      showToast("Hãy mở hoặc thêm ít nhất 1 ảnh trước khi lưu PDF.");
      return;
    }
    await ensureAppleDocsHydrated(targets);
    const payload = buildPdfLayoutPayload();
    if (outputPath) payload.outputPath = outputPath;
    const data = await api("/api/pdf/export", payload, `Đang lưu file PDF (${targets.length} ảnh)…`);
    applyServerState(data, true);
  }

  window.__onNativeSavePdfPath = (chosenPath) => {
    if (!chosenPath) return;
    runExportPdfWithPath(chosenPath);
  };

  window.__onNativePrintDone = (success, errMsg) => {
    if (errMsg) {
      showToast(errMsg);
    } else if (success) {
      showToast("Đã gửi lệnh in tới máy in.");
    }
  };

  async function saveAsPdf() {
    const targets = getPdfTargetDocs();
    if (!targets.length) {
      showToast("Hãy mở hoặc thêm ít nhất 1 ảnh trước khi lưu PDF.");
      return;
    }
    // Trên macOS native: mở NSSavePanel sheet và đặt con trỏ trực tiếp tại ô tên file để gõ ngay lập tức
    if (window.webkit?.messageHandlers?.nativeBridge) {
      const firstPath = targets[0]?.filePath || "";
      const initialDir = firstPath ? firstPath.replace(/\/[^/]+$/, "") : "";
      const defaultName = `TaiLieu_${state.pdf.imagesPerPage}anh_trang.pdf`;
      window.webkit.messageHandlers.nativeBridge.postMessage({
        action: "savePdfDialog",
        defaultName,
        initialDir,
      });
      return;
    }
    await runExportPdfWithPath(null);
  }

  async function runDirectPrint() {
    const targets = getPdfTargetDocs();
    if (!targets.length) {
      showToast("Hãy mở hoặc thêm ít nhất 1 ảnh trước khi in.");
      return;
    }
    await ensureAppleDocsHydrated(targets);
    const payload = buildPdfLayoutPayload();
    const data = await api("/api/pdf/prepare-print", payload, `Đang chuẩn bị bản in (${targets.length} ảnh)…`);

    // macOS native: mở trực tiếp hộp thoại In hệ thống (NSPrintOperation + PDFKit)
    if (window.webkit?.messageHandlers?.nativeBridge) {
      window.webkit.messageHandlers.nativeBridge.postMessage({
        action: "printPdf",
        pdfPath: data.pdfPath,
        pageSize: data.pageSize,
        orientation: data.orientation,
      });
      return;
    }

    // Windows (pywebview WebView2) & trình duyệt: nạp trang in chuẩn khổ giấy vào iframe ẩn và gọi hộp thoại In gốc
    const frame = el.printFrame;
    if (!frame || !data.printViewUrl) {
      showToast("Không mở được hộp thoại in trên môi trường hiện tại.");
      return;
    }
    setBusy(true, "Đang mở hộp thoại máy in…");
    frame.onload = () => {
      try {
        const fdoc = frame.contentDocument || frame.contentWindow?.document;
        const imgs = fdoc ? Array.from(fdoc.querySelectorAll("img")) : [];
        const waits = imgs.map((im) =>
          im.complete
            ? Promise.resolve()
            : new Promise((res) => {
                im.onload = res;
                im.onerror = res;
              })
        );
        Promise.all(waits).then(() => {
          setBusy(false);
          try {
            frame.contentWindow.focus();
            frame.contentWindow.print();
          } catch (err) {
            showToast(`Không mở được hộp thoại in: ${err.message || err}`);
          }
        });
      } catch (err) {
        setBusy(false);
        showToast(`Lỗi chuẩn bị bản in: ${err.message || err}`);
      }
    };
    frame.src = `${data.printViewUrl}?t=${Date.now()}`;
  }

  function setupDragAndDrop() {
    let dragCounter = 0;
    window.addEventListener("dragenter", (e) => {
      if (dragFromIdx >= 0 || !e.dataTransfer?.types?.includes("Files")) return;
      e.preventDefault();
      dragCounter++;
      el.dropOverlay.classList.remove("hidden");
    });
    window.addEventListener("dragover", (e) => {
      if (dragFromIdx >= 0) return;
      e.preventDefault();
    });
    window.addEventListener("dragleave", () => {
      if (dragFromIdx >= 0) return;
      dragCounter = Math.max(0, dragCounter - 1);
      if (dragCounter === 0) el.dropOverlay.classList.add("hidden");
    });
    window.addEventListener("drop", async (e) => {
      if (dragFromIdx >= 0) return;
      e.preventDefault();
      dragCounter = 0;
      el.dropOverlay.classList.add("hidden");
      const files = Array.from(e.dataTransfer.files || []).filter(
        (f) =>
          f.type.startsWith("image/") ||
          /\.(jpg|jpeg|jfif|png|heic|heif|hif|avif|webp|bmp|tif|tiff|gif|jp2|j2k|ico|tga|ppm|pgm|pbm)$/i.test(f.name || "")
      );
      if (!files.length) return;
      setBusy(true, `Đang mở ${files.length} ảnh…`);
      try {
        const encoded = await Promise.all(
          files.map(
            (f) =>
              new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve({ name: f.name, dataUrl: reader.result });
                reader.onerror = reject;
                reader.readAsDataURL(f);
              })
          )
        );
        const data = await api("/api/upload", { files: encoded, replace: false });
        if (data.documents && data.documents.length && state.checkedIds.size === 0) {
          const sel = data.documents[Math.max(0, data.selectedIndex)] || data.documents[0];
          state.checkedIds = new Set([sel.id]);
          state.lastCheckedIdx = Math.max(0, data.selectedIndex);
        }
        applyServerState(data, true);
      } finally {
        setBusy(false);
      }
    });
  }

  function setupStagePanZoom() {
    const vp = $("stageViewport");
    let panning = false;
    let sx = 0,
      sy = 0,
      ox = 0,
      oy = 0;

    // Tắt hoàn toàn hành vi pinch-to-zoom mặc định của trackpad macOS
    window.addEventListener("gesturestart", (e) => e.preventDefault(), { passive: false });
    window.addEventListener("gesturechange", (e) => e.preventDefault(), { passive: false });

    // Trạng thái nhận diện vuốt ngang 2 ngón tay trên trackpad macOS (có phản hồi kéo trực tiếp & khóa quán tính)
    let swipeAccumX = 0;
    let swipeLocked = false;
    let swipeLastTriggerAt = 0;
    let swipePrevAbsX = 0;
    let swipeResetTimer = null;
    let swipeUnlockTimer = null;

    // Cuộn dọc bằng con lăn chuột / trackpad để chuyển trang trong màn hình xem trước Ghép ảnh
    let pdfWheelAccumY = 0;
    let pdfWheelLocked = false;
    let pdfWheelLastTriggerAt = 0;
    let pdfWheelPrevAbsY = 0;
    let pdfWheelResetTimer = null;
    let pdfWheelUnlockTimer = null;
    let wheelPanTimer = null;

    function stepPdfPreviewPage(dir) {
      const total = Math.max(1, state.pdf.totalPages);
      const nextPage = state.pdf.pageIndex + dir;
      if (nextPage >= 0 && nextPage < total) {
        state.pdf.pageIndex = nextPage;
        refreshPdfPreview();
      }
    }

    function resetLiveSwipeDrag() {
      el.stageImage.classList.remove("swiping-live");
      updateLivePreviewTransform();
    }

    el.viewerWrap.addEventListener(
      "wheel",
      (e) => {
        if (!state.documents.length) return;
        e.preventDefault();

        // Nếu đang cuộn trên dải Filmstrip hoặc cột sắp xếp ảnh -> cuộn mượt danh sách thumbnail
        if (e.target.closest && e.target.closest("#filmstripWrap")) {
          const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
          el.filmstripTrack.scrollLeft += delta;
          return;
        }
        if (e.target.closest && e.target.closest("#pdfOrderWrap")) {
          el.pdfOrderTrack.scrollTop += e.deltaY;
          return;
        }

        // Không dùng trackpad (kể cả chụm 2 ngón / cuộn dọc) để zoom ảnh
        if (e.ctrlKey || e.metaKey) {
          return;
        }

        const absX = Math.abs(e.deltaX);
        const absY = Math.abs(e.deltaY);

        // Khi người dùng chủ động phóng to bằng nút/thanh kéo (> 105%), vuốt/cuộn để di chuyển vùng xem ảnh
        if (state.zoom > 1.05) {
          el.stageImage.classList.add("swiping-live");
          state.panX -= e.deltaX;
          state.panY -= e.deltaY;
          updateLivePreviewTransform();
          clearTimeout(wheelPanTimer);
          wheelPanTimer = setTimeout(() => el.stageImage.classList.remove("swiping-live"), 90);
          return;
        }

        const canSwipeSingle =
          state.mode === "edit" && state.viewMode === "single" && !state.quadCrop.active && state.zoom <= 1.05;
        const canSwipePdf = state.mode === "pdf" && state.zoom <= 1.05;

        // Cuộn dọc bằng con lăn chuột / trackpad: chuyển ảnh đang xem (Chỉnh sửa ảnh) hoặc chuyển trang xem trước (Ghép ảnh)
        if ((canSwipeSingle || canSwipePdf) && absY >= absX && absY > 1.5) {
          clearTimeout(pdfWheelUnlockTimer);
          pdfWheelUnlockTimer = setTimeout(() => {
            pdfWheelLocked = false;
            pdfWheelAccumY = 0;
            pdfWheelPrevAbsY = 0;
          }, 170);

          const now = performance.now();
          if (pdfWheelLocked) {
            if (now - pdfWheelLastTriggerAt > 180 && absY >= 24 && absY >= pdfWheelPrevAbsY) {
              pdfWheelLocked = false;
              pdfWheelAccumY = 0;
            } else {
              pdfWheelPrevAbsY = absY;
              return;
            }
          }

          pdfWheelAccumY += e.deltaY;
          pdfWheelPrevAbsY = absY;

          clearTimeout(pdfWheelResetTimer);
          pdfWheelResetTimer = setTimeout(() => {
            pdfWheelAccumY = 0;
          }, 150);

          if (Math.abs(pdfWheelAccumY) >= 40) {
            const dir = pdfWheelAccumY > 0 ? 1 : -1;
            pdfWheelAccumY = 0;
            pdfWheelLocked = true;
            pdfWheelLastTriggerAt = now;
            if (canSwipeSingle) {
              stepSelectedImage(dir, true);
            } else {
              stepPdfPreviewPage(dir);
            }
          }
          return;
        }

        // Chế độ xem đơn kiểu Apple Photos (hoặc xem trước Ghép ảnh): vuốt ngang 2 ngón để chuyển ảnh/trang trái/phải
        if ((canSwipeSingle || canSwipePdf) && absX > absY * 1.15 && absX > 1.5) {
          clearTimeout(swipeUnlockTimer);
          swipeUnlockTimer = setTimeout(() => {
            swipeLocked = false;
            swipeAccumX = 0;
            swipePrevAbsX = 0;
            resetLiveSwipeDrag();
          }, 180);

          if (swipeLocked) {
            const now = performance.now();
            // Bắt cú vuốt mới rõ rệt ngay cả khi quán tính cũ chưa tắt hẳn
            if (now - swipeLastTriggerAt > 280 && absX >= 18 && absX > swipePrevAbsX + 12) {
              swipeLocked = false;
              swipeAccumX = 0;
            } else {
              swipePrevAbsX = absX;
              return;
            }
          }

          swipeAccumX += e.deltaX;
          swipePrevAbsX = absX;

          // Phản hồi kéo nhẹ trực tiếp theo ngón tay (kiểu Apple Photos)
          if (canSwipeSingle) {
            const atEdge =
              (swipeAccumX > 0 && state.selectedIndex >= state.documents.length - 1) ||
              (swipeAccumX < 0 && state.selectedIndex <= 0);
            const maxShift = atEdge ? 18 : 44;
            const visualShift = Math.max(-maxShift, Math.min(maxShift, -swipeAccumX * (atEdge ? 0.35 : 0.72)));
            el.stageImage.classList.add("swiping-live");
            const angle = parseFloat(el.rngAngle.value) || 0;
            el.stageImage.style.transform = `translate(${visualShift}px, 0px) scale(${state.zoom}) rotate(${-angle}deg)`;
          }

          clearTimeout(swipeResetTimer);
          swipeResetTimer = setTimeout(() => {
            swipeAccumX = 0;
            resetLiveSwipeDrag();
          }, 150);

          if (Math.abs(swipeAccumX) >= 42) {
            const dir = swipeAccumX > 0 ? 1 : -1;
            swipeAccumX = 0;
            swipeLocked = true;
            swipeLastTriggerAt = performance.now();
            el.stageImage.classList.remove("swiping-live");
            if (canSwipeSingle) {
              stepSelectedImage(dir, true);
            } else if (canSwipePdf) {
              const total = Math.max(1, state.pdf.totalPages);
              const nextPage = state.pdf.pageIndex + dir;
              if (nextPage >= 0 && nextPage < total) {
                state.pdf.pageIndex = nextPage;
                refreshPdfPreview();
              } else {
                playStageSwipeEffect(dir > 0 ? "swipe-bounce-left" : "swipe-bounce-right");
              }
            }
          }
        }
      },
      { passive: false }
    );

    vp.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || state.zoom <= 1.02) return;
      panning = true;
      sx = e.clientX;
      sy = e.clientY;
      ox = state.panX;
      oy = state.panY;
      el.stageImage.classList.add("swiping-live");
      vp.setPointerCapture(e.pointerId);
    });
    vp.addEventListener("pointermove", (e) => {
      if (!panning) return;
      state.panX = ox + (e.clientX - sx);
      state.panY = oy + (e.clientY - sy);
      updateLivePreviewTransform();
    });
    const stopPanning = () => {
      if (!panning) return;
      panning = false;
      el.stageImage.classList.remove("swiping-live");
    };
    vp.addEventListener("pointerup", stopPanning);
    vp.addEventListener("pointercancel", stopPanning);

    // Nhấp đúp ảnh phóng lớn để quay về lưới xem trước
    el.stageImage.addEventListener("dblclick", (e) => {
      e.stopPropagation();
      if (state.mode === "edit" && state.viewMode === "single") {
        exitSingleView();
      }
    });
    vp.addEventListener("dblclick", () => {
      if (state.mode === "edit" && state.viewMode === "single") {
        exitSingleView();
      }
    });

    // Nhấp chuột phải lên ảnh phóng lớn để mở menu ngữ cảnh
    el.stageImage.addEventListener("contextmenu", (e) => {
      if (state.mode !== "edit" || state.viewMode !== "single" || !currentDoc()) return;
      e.preventDefault();
      e.stopPropagation();
      openImageContextMenu(e.clientX, e.clientY, currentDoc(), state.selectedIndex);
    });

    // Kéo khung chữ nhật chọn nhiều ảnh (Marquee) & nhấp khoảng trống để bỏ chọn kiểu Apple Photos
    let marqueeActive = false;
    let marqueeDragged = false;
    let mqStartX = 0;
    let mqStartY = 0;
    let mqBaseSelection = new Set();

    el.gridWrap.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || state.mode !== "edit" || state.viewMode !== "grid") return;
      if (e.target.closest(".photo-card, button, input")) return;
      marqueeActive = true;
      marqueeDragged = false;
      mqStartX = e.clientX;
      mqStartY = e.clientY;
      mqBaseSelection = e.metaKey || e.ctrlKey || e.shiftKey ? new Set(state.checkedIds) : new Set();
    });

    window.addEventListener("pointermove", (e) => {
      if (!marqueeActive) return;
      const dx = e.clientX - mqStartX;
      const dy = e.clientY - mqStartY;
      if (!marqueeDragged && Math.hypot(dx, dy) < 6) return;
      marqueeDragged = true;

      const left = Math.min(mqStartX, e.clientX);
      const top = Math.min(mqStartY, e.clientY);
      const width = Math.abs(dx);
      const height = Math.abs(dy);

      el.gridMarquee.classList.remove("hidden");
      el.gridMarquee.style.left = `${left}px`;
      el.gridMarquee.style.top = `${top}px`;
      el.gridMarquee.style.width = `${width}px`;
      el.gridMarquee.style.height = `${height}px`;

      const nextSel = new Set(mqBaseSelection);
      const cards = el.photoGrid.querySelectorAll(".photo-card");
      cards.forEach((cardEl) => {
        const r = cardEl.getBoundingClientRect();
        const hit = !(r.right < left || r.left > left + width || r.bottom < top || r.top > top + height);
        const docId = cardEl.dataset.docId;
        if (hit && docId) nextSel.add(docId);
        cardEl.classList.toggle("selected", !!docId && nextSel.has(docId));
      });
      state.checkedIds = nextSel;
    });

    window.addEventListener("pointerup", () => {
      if (!marqueeActive) return;
      marqueeActive = false;
      el.gridMarquee.classList.add("hidden");
      if (marqueeDragged) {
        if (state.checkedIds.size > 0) {
          const firstIdx = state.documents.findIndex((d) => state.checkedIds.has(d.id));
          if (firstIdx >= 0) {
            state.lastCheckedIdx = firstIdx;
            if (firstIdx !== state.selectedIndex) {
              api("/api/select", { index: firstIdx }).then((d) => applyServerState(d, false));
              return;
            }
          }
        }
        renderAll();
      } else if (state.checkedIds.size > 0) {
        clearAllGridChecks();
      }
    });

    // Nhấp đúp khoảng trống tại lưới để thêm ảnh
    el.gridWrap.addEventListener("dblclick", (e) => {
      if (e.target.closest(".photo-card")) return;
      openFilesDialog(false);
    });
    el.emptyState.addEventListener("dblclick", (e) => {
      if (e.target.closest("button")) return;
      openFilesDialog(true);
    });

    el.gridWrap.addEventListener(
      "wheel",
      (e) => {
        hideContextMenu();
        if (e.ctrlKey || e.metaKey) {
          e.preventDefault();
        }
      },
      { passive: false }
    );

    // Điều khiển chế độ xem đơn kiểu Apple Photos
    el.btnSingleBack.onclick = exitSingleView;
    el.btnSinglePrev.onclick = (e) => {
      e.stopPropagation();
      stepSelectedImage(-1, true);
    };
    el.btnSingleNext.onclick = (e) => {
      e.stopPropagation();
      stepSelectedImage(1, true);
    };
    el.btnSingleZoomOut.onclick = () => adjustZoom(0.84);
    el.btnSingleZoomIn.onclick = () => adjustZoom(1.2);
    el.btnSingleZoomReset.onclick = () => setZoom(1);
    el.rngSingleZoom.oninput = () => setZoom(parseInt(el.rngSingleZoom.value, 10) / 100);
  }

  async function openFilesDialog(replace) {
    hideContextMenu();
    if (window.webkit?.messageHandlers?.nativeBridge) {
      window.webkit.messageHandlers.nativeBridge.postMessage({ action: "openFiles", replace: !!replace });
      return;
    }
    const data = await api("/api/open-dialog", { replace }, replace ? "Đang mở ảnh…" : "Đang thêm ảnh…");
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.compareOriginal = false;
    state.viewMode = "grid";
    if (replace || state.checkedIds.size === 0) {
      state.checkedIds.clear();
      if (data.documents && data.documents.length) {
        const selIdx = Math.max(0, data.selectedIndex);
        state.checkedIds.add((data.documents[selIdx] || data.documents[0]).id);
        state.lastCheckedIdx = selIdx;
      }
    }
    applyServerState(data, true);
  }

  // Mở ảnh khi người dùng nhấp đúp từ Finder hoặc đặt PicCrop làm trình xem ảnh mặc định
  window.__onNativeOpenExternalFiles = async (paths) => {
    if (!paths || !paths.length) return;
    const data = await api(
      "/api/open-paths",
      { paths, replace: state.documents.length === 0 },
      `Đang mở ${paths.length} ảnh…`
    );
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.compareOriginal = false;
    state.mode = "edit";
    if (data.documents && data.documents.length) {
      const targetIdx = data.documents.length - 1;
      const targetDoc = data.documents[targetIdx];
      state.checkedIds = new Set([targetDoc.id]);
      state.lastCheckedIdx = targetIdx;
      // Mở 1 ảnh trực tiếp từ Finder -> vào thẳng chế độ xem đơn kiểu Apple Photos
      state.viewMode = paths.length === 1 && data.documents.length === 1 ? "single" : "grid";
    }
    applyServerState(data, false);
  };

  window.__onNativeFilesSelected = async (paths, replace) => {
    if (!paths || !paths.length) return;
    const data = await api(
      "/api/open-paths",
      { paths, replace: !!replace },
      replace ? `Đang mở ${paths.length} mục…` : `Đang thêm ${paths.length} mục…`
    );
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.compareOriginal = false;
    state.viewMode = "grid";
    if (replace || state.checkedIds.size === 0) {
      state.checkedIds.clear();
      if (data.documents && data.documents.length) {
        const selIdx = Math.max(0, data.selectedIndex);
        state.checkedIds.add((data.documents[selIdx] || data.documents[0]).id);
        state.lastCheckedIdx = selIdx;
      }
    }
    applyServerState(data, true);
  };

  // ------------------------------------------------------------------
  // Gắn sự kiện
  // ------------------------------------------------------------------

  // ------------------------------------------------------------------
  // Thanh Menu Windows / Linux & Hộp thoại Giới thiệu PicCrop
  // ------------------------------------------------------------------

  let activeWinMenu = null;

  function syncWinMenuBarVisibility() {
    if (!el.winMenuBar) return;
    // Chỉ hiển thị thanh menu trong cửa sổ khi chạy trên Windows / Linux (macOS đã có menu hệ thống phía trên màn hình)
    const isMac = state.platform === "darwin" || !!window.webkit?.messageHandlers?.nativeBridge;
    el.winMenuBar.classList.toggle("hidden", isMac);
  }

  function openAboutModal() {
    el.aboutTitle.textContent = "PicCrop";
    el.aboutVersion.textContent = `Phiên bản ${state.version || "1.0.0"}`;
    el.aboutAuthor.textContent = state.author || "Lưu Thành Trung";
    el.aboutEmail.textContent = state.email || "trunglt@co-opbank.vn";
    el.aboutModalBackdrop.classList.remove("hidden");
  }

  function closeAboutModal() {
    el.aboutModalBackdrop.classList.add("hidden");
  }

  function closeWinMenu() {
    activeWinMenu = null;
    if (el.winMenuDropdown) el.winMenuDropdown.classList.add("hidden");
    if (el.winMenuBar) {
      el.winMenuBar.querySelectorAll(".win-menu-btn").forEach((b) => b.classList.remove("open"));
    }
  }

  function getWinMenuItems(menuKey) {
    const hasDocs = state.documents.length > 0;
    const doc = currentDoc();
    const saveTargets = getSaveTargetDocs();
    const canSave = saveTargets.length > 0;

    if (menuKey === "file") {
      return [
        { label: "Mở ảnh…", shortcut: "Ctrl+O", action: () => openFilesDialog(true) },
        { label: "Thêm ảnh vào danh sách…", shortcut: "Ctrl+Shift+O", action: () => openFilesDialog(false) },
        ...(state.hasWindowsICloudPhotos
          ? [{ label: "iCloud / Apple Photos…", action: () => openApplePhotosLibrary() }]
          : []),
        { sep: true },
        { label: "Save", shortcut: "Ctrl+S", disabled: !canSave, action: () => handleSaveOverwrite() },
        { label: "Save As…", shortcut: "Ctrl+Shift+S", disabled: !canSave, action: () => handleSaveAs() },
        { label: "Đổi tên file ảnh…", shortcut: "F2", disabled: !doc, action: () => doc && openRenameModal(doc) },
        {
          label: "Chuyển vào Thùng rác…",
          shortcut: "Ctrl+Del",
          disabled: !hasDocs,
          danger: true,
          action: () => deleteDocsFromComputer(),
        },
        { sep: true },
        {
          label: "Print to ...",
          shortcut: "Ctrl+P",
          disabled: !hasDocs,
          action: () => {
            if (state.mode !== "pdf") switchMode("pdf");
            openPrintToModal();
          },
        },
        { sep: true },
        {
          label: "Đặt thư mục mặc định khi mở…",
          action: () => pickDefaultStartupFolder(),
        },
        {
          label: "Đặt làm trình xem ảnh mặc định…",
          action: async () => {
            const data = await api("/api/set-default-viewer", {}, "Đang mở cài đặt ứng dụng mặc định…");
            applyServerState(data, true);
          },
        },
        {
          label: "Thoát PicCrop",
          shortcut: "Alt+F4",
          action: () => api("/api/request-quit", {}),
        },
      ];
    }

    if (menuKey === "edit") {
      return [
        { label: "Hoàn tác", shortcut: "Ctrl+Z", disabled: el.btnUndo.disabled, action: () => runEdit("undo") },
        { label: "Làm lại", shortcut: "Ctrl+Y", disabled: el.btnRedo.disabled, action: () => runEdit("redo") },
        { sep: true },
        {
          label: "Crop ảnh tự động",
          shortcut: "Ctrl+T",
          disabled: !hasDocs,
          action: () => el.btnAutoCropSmart.click(),
        },
        {
          label: "Chỉnh 4 góc (Kính lúp)",
          shortcut: "Ctrl+K",
          disabled: !doc,
          action: () => enterQuadCropMode(),
        },
        {
          label: "Xoay phải 90°",
          shortcut: "R",
          disabled: !hasDocs,
          action: () => runEdit("rotate_cw"),
        },
        {
          label: "Tối ưu ảnh tự động",
          disabled: !hasDocs,
          action: () => el.btnAutoTune.click(),
        },
        {
          label: "Xóa nền (Remove Background)",
          disabled: !hasDocs,
          action: () => el.btnRemoveBg.click(),
        },
        { sep: true },
        { label: "Khôi phục mặc định…", action: () => resetAppDefaults() },
      ];
    }

    if (menuKey === "view") {
      return [
        {
          label: (state.mode === "edit" ? "✓ " : "") + "Chỉnh sửa ảnh",
          action: () => switchMode("edit"),
        },
        {
          label: (state.mode === "pdf" ? "✓ " : "") + "Ghép ảnh",
          action: () => switchMode("pdf"),
        },
        { sep: true },
        {
          label: "Ẩn/Hiện thanh công cụ bên phải",
          shortcut: "Ctrl+\\",
          action: () => el.btnToggleInspector.click(),
        },
        {
          label:
            (state.settings?.inspectorVisibleOnOpen !== false ? "✓ " : "") +
            "Hiện thanh công cụ bên phải khi mở ứng dụng",
          action: () => toggleInspectorVisibleOnOpen(),
        },
        { sep: true },
        {
          label: "Đổi giao diện Sáng / Tối",
          shortcut: "Ctrl+D",
          action: () => el.btnTheme.click(),
        },
      ];
    }

    if (menuKey === "help") {
      return [
        { label: "Giới thiệu PicCrop", action: () => openAboutModal() },
      ];
    }

    return [];
  }

  function openWinMenu(menuKey, anchorBtn) {
    hideContextMenu();
    activeWinMenu = menuKey;
    el.winMenuBar.querySelectorAll(".win-menu-btn").forEach((b) => {
      b.classList.toggle("open", b.dataset.menu === menuKey);
    });

    const items = getWinMenuItems(menuKey);
    el.winMenuDropdown.innerHTML = "";
    items.forEach((it) => {
      if (it.sep) {
        const sep = document.createElement("div");
        sep.className = "ctx-sep";
        el.winMenuDropdown.appendChild(sep);
        return;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ctx-item" + (it.danger ? " danger" : "");
      btn.disabled = !!it.disabled;
      btn.innerHTML = `<span>${escapeHtml(it.label)}</span>${
        it.shortcut ? `<span class="ctx-shortcut">${escapeHtml(it.shortcut)}</span>` : ""
      }`;
      btn.onclick = (e) => {
        e.stopPropagation();
        closeWinMenu();
        if (!it.disabled && it.action) it.action();
      };
      el.winMenuDropdown.appendChild(btn);
    });

    const rect = anchorBtn.getBoundingClientRect();
    el.winMenuDropdown.style.left = `${Math.max(6, Math.round(rect.left))}px`;
    el.winMenuDropdown.style.top = `${Math.round(rect.bottom + 2)}px`;
    el.winMenuDropdown.classList.remove("hidden");
  }

  function setupWinMenuBar() {
    if (!el.winMenuBar) return;
    el.winMenuBar.querySelectorAll(".win-menu-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const key = btn.dataset.menu;
        if (activeWinMenu === key) {
          closeWinMenu();
        } else {
          openWinMenu(key, btn);
        }
      });
      btn.addEventListener("mouseenter", () => {
        if (activeWinMenu && activeWinMenu !== btn.dataset.menu) {
          openWinMenu(btn.dataset.menu, btn);
        }
      });
    });

    window.addEventListener("mousedown", (e) => {
      if (!activeWinMenu) return;
      if (e.target.closest("#winMenuBar") || e.target.closest("#winMenuDropdown")) return;
      closeWinMenu();
    });
    window.addEventListener("blur", closeWinMenu);

    el.btnCloseAbout.onclick = closeAboutModal;
    el.btnOkAbout.onclick = closeAboutModal;
    el.aboutModalBackdrop.onclick = (e) => {
      if (e.target === el.aboutModalBackdrop) closeAboutModal();
    };
  }

  // ------------------------------------------------------------------
  // Cây thư mục duyệt ảnh trực tiếp kiểu macOS Finder (Left Folder Tree)
  // ------------------------------------------------------------------

  const ftState = {
    favorites: [],
    volumes: [],
    home: "",
    expanded: new Set(),
    childrenCache: new Map(), // path -> [{ name, path, hasChildren }]
  };

  function syncFolderSidebarVisibility() {
    if (!el.folderSidebar) return;
    const hide = state.mode === "pdf" || state.folderSidebarCollapsed;
    el.folderSidebar.classList.toggle("hidden", hide);
    if (el.btnToggleFolderSidebar) {
      el.btnToggleFolderSidebar.classList.toggle("active", !state.folderSidebarCollapsed);
    }
  }

  function ftIconSvg(kind) {
    if (kind === "apple") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="9" cy="9" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>';
    }
    if (kind === "google") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a5 5 0 0 1 5 5H7a5 5 0 0 1 5-5z"/><path d="M22 12a5 5 0 0 1-5 5V7a5 5 0 0 1 5 5z"/><path d="M12 22a5 5 0 0 1-5-5h10a5 5 0 0 1-5 5z"/><path d="M2 12a5 5 0 0 1 5-5v10a5 5 0 0 1-5-5z"/></svg>';
    }
    if (kind === "drive") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="13" width="20" height="7" rx="2"/><path d="M6 16.5h.01M10 16.5h.01"/><path d="M4 13 6.5 5h11L20 13"/></svg>';
    }
    if (kind === "home") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m3 10 9-7 9 7v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>';
    }
    return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>';
  }

  function isDefaultStartupFolder(folderPath) {
    if (!folderPath || !state.settings?.defaultFolder) return false;
    return state.settings.defaultFolder === folderPath;
  }

  async function setDefaultStartupFolder(folderPath, label = "") {
    try {
      const data = await api("/api/settings", {
        defaultFolder: folderPath || "",
        defaultFolderLabel: label || "",
      });
      applyServerState(data, true);
      renderFolderTree();
      renderFolderBreadcrumb();
    } catch (err) {
      showToast(err.message || "Không lưu được thư mục mặc định.");
    }
  }

  async function pickDefaultStartupFolder() {
    try {
      const data = await api("/api/fs/pick-default-folder", {}, "Đang chọn thư mục mặc định…");
      if (data.cancelled) return;
      state.mode = "edit";
      state.viewMode = "grid";
      state.checkedIds.clear();
      state.pdfSelectedIds.clear();
      state.pdfEmptyExplicit = false;
      if (data.documents && data.documents.length) {
        state.checkedIds.add(data.documents[0].id);
        state.lastCheckedIdx = 0;
      }
      applyServerState(data, true);
      renderFolderTree();
    } catch (err) {
      showToast(err.message || "Không chọn được thư mục mặc định.");
    }
  }

  window.__pickDefaultStartupFolder = pickDefaultStartupFolder;

  function openFolderContextMenu(clientX, clientY, folderPath, label = "") {
    if (!folderPath) return;
    const isDef = isDefaultStartupFolder(folderPath);
    const items = [
      {
        label: "Mở thư mục này",
        action: () => {
          if (folderPath.startsWith("apple_photos://")) {
            const albId = folderPath.slice("apple_photos://".length) || "all";
            browseAppleAlbumInGrid(albId, label || "Apple Photos");
          } else {
            browseFolderPath(folderPath);
          }
        },
      },
      { sep: true },
      isDef
        ? {
            label: "Bỏ đặt làm thư mục mặc định",
            action: () => setDefaultStartupFolder("", ""),
          }
        : {
            label: "★ Đặt làm thư mục mặc định khi mở ứng dụng",
            action: () => setDefaultStartupFolder(folderPath, label),
          },
    ];

    el.imgContextMenu.innerHTML = "";
    items.forEach((it) => {
      if (it.sep) {
        const sep = document.createElement("div");
        sep.className = "ctx-sep";
        el.imgContextMenu.appendChild(sep);
        return;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ctx-item";
      btn.innerHTML = `<span>${escapeHtml(it.label)}</span>`;
      btn.onclick = (ev) => {
        ev.stopPropagation();
        hideContextMenu();
        it.action();
      };
      el.imgContextMenu.appendChild(btn);
    });

    el.imgContextMenu.classList.remove("hidden");
    const menuRect = el.imgContextMenu.getBoundingClientRect();
    const pad = 10;
    let x = clientX;
    let y = clientY;
    if (x + menuRect.width + pad > window.innerWidth) x = Math.max(pad, window.innerWidth - menuRect.width - pad);
    if (y + menuRect.height + pad > window.innerHeight) y = Math.max(pad, window.innerHeight - menuRect.height - pad);
    el.imgContextMenu.style.left = `${x}px`;
    el.imgContextMenu.style.top = `${y}px`;
  }

  function renderFolderTreeNode(node, depth = 0) {
    const wrap = document.createElement("div");
    wrap.className = "ft-node";

    const isExpanded = ftState.expanded.has(node.path);
    const isActive = state.currentFolder && state.currentFolder === node.path;
    const isDef = isDefaultStartupFolder(node.path);

    const row = document.createElement("div");
    row.className = "ft-row" + (isActive ? " active" : "");
    row.style.paddingLeft = `${6 + depth * 14}px`;
    row.title = isDef ? `${node.path} (Thư mục mặc định khi mở)` : node.path;

    const chev = document.createElement("button");
    chev.type = "button";
    chev.className = "ft-chevron" + (isExpanded ? " expanded" : "") + (!node.hasChildren ? " leaf" : "");
    chev.textContent = "▸";
    chev.onclick = async (e) => {
      e.stopPropagation();
      if (!node.hasChildren) return;
      if (ftState.expanded.has(node.path)) {
        ftState.expanded.delete(node.path);
        renderFolderTree();
      } else {
        ftState.expanded.add(node.path);
        if (!ftState.childrenCache.has(node.path)) {
          try {
            const res = await api(`/api/fs/children?path=${encodeURIComponent(node.path)}`);
            ftState.childrenCache.set(node.path, res.folders || []);
          } catch {
            ftState.childrenCache.set(node.path, []);
          }
        }
        renderFolderTree();
      }
    };

    const iconWrap = document.createElement("span");
    iconWrap.innerHTML = ftIconSvg(node.icon || "folder");
    const lbl = document.createElement("span");
    lbl.className = "ft-label";
    lbl.textContent = node.name;

    row.appendChild(chev);
    row.appendChild(iconWrap.firstElementChild);
    row.appendChild(lbl);
    if (isDef) {
      const star = document.createElement("span");
      star.className = "ft-star-badge";
      star.textContent = "★";
      star.title = "Thư mục mặc định khi mở ứng dụng";
      row.appendChild(star);
    }

    row.addEventListener("click", () => {
      browseFolderPath(node.path);
    });
    row.addEventListener("dblclick", (e) => {
      e.stopPropagation();
      if (node.hasChildren) chev.click();
    });
    row.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openFolderContextMenu(e.clientX, e.clientY, node.path, node.name);
    });

    wrap.appendChild(row);

    if (isExpanded) {
      const children = ftState.childrenCache.get(node.path) || [];
      if (children.length) {
        const subWrap = document.createElement("div");
        subWrap.className = "ft-children";
        children.forEach((child) => subWrap.appendChild(renderFolderTreeNode(child, depth + 1)));
        wrap.appendChild(subWrap);
      }
    }

    return wrap;
  }

  function renderFolderTree() {
    if (!el.folderTreeBody) return;
    el.folderTreeBody.innerHTML = "";

    // 1. Thư viện ảnh hệ thống (chỉ hiện mục này khi có Apple Photos trên macOS hoặc iCloud Photos trên Windows)
    if (hasNativeApplePhotos() || state.hasWindowsICloudPhotos) {
      const libTitle = document.createElement("div");
      libTitle.className = "ft-section-title";
      libTitle.textContent = "Thư viện ảnh";
      el.folderTreeBody.appendChild(libTitle);
    }

    if (hasNativeApplePhotos()) {
      const apWrap = document.createElement("div");
      apWrap.className = "ft-node";
      const apIsActive = !!(state.currentFolder && state.currentFolder === "apple_photos://all");

      const apRow = document.createElement("div");
      apRow.className = "ft-row apple-item" + (apIsActive ? " active" : "");

      const apChev = document.createElement("button");
      apChev.type = "button";
      apChev.className = "ft-chevron" + (apBrowse.expanded ? " expanded" : "");
      apChev.textContent = "▸";
      apChev.onclick = (e) => {
        e.stopPropagation();
        if (apBrowse.expanded) {
          apBrowse.expanded = false;
          renderFolderTree();
        } else {
          apBrowse.expanded = true;
          if (!apBrowse.albums.length) {
            apBrowse.pendingAutoBrowse = false;
            window.webkit?.messageHandlers?.nativeBridge?.postMessage({ action: "applePhotosRequestAlbums" });
          }
          renderFolderTree();
        }
      };

      const apIcon = document.createElement("span");
      apIcon.innerHTML = ftIconSvg("apple");
      const apLbl = document.createElement("span");
      apLbl.className = "ft-label";
      apLbl.textContent = "Apple Photos";

      apRow.appendChild(apChev);
      apRow.appendChild(apIcon.firstElementChild);
      apRow.appendChild(apLbl);
      if (isDefaultStartupFolder("apple_photos://all")) {
        const star = document.createElement("span");
        star.className = "ft-star-badge";
        star.textContent = "★";
        star.title = "Thư mục mặc định khi mở ứng dụng";
        apRow.appendChild(star);
      }
      apRow.onclick = () => openApplePhotosDirect();
      apRow.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        e.stopPropagation();
        openFolderContextMenu(e.clientX, e.clientY, "apple_photos://all", "Apple Photos");
      });
      apWrap.appendChild(apRow);

      if (apBrowse.expanded && apBrowse.albums.length) {
        const sub = document.createElement("div");
        sub.className = "ft-children";
        apBrowse.albums.forEach((alb) => {
          const albKey = `apple_photos://${alb.id}`;
          const row = document.createElement("div");
          const active = state.currentFolder === albKey;
          const isDefAlb = isDefaultStartupFolder(albKey);
          row.className = "ft-row" + (active ? " active" : "");
          row.style.paddingLeft = "22px";
          row.title = `${alb.title} (${alb.count} ảnh)`;
          row.innerHTML = `<span class="ft-chevron leaf">▸</span>${ftIconSvg("folder")}<span class="ft-label">${escapeHtml(
            alb.title
          )}</span>${isDefAlb ? '<span class="ft-star-badge" title="Mặc định khi mở">★</span>' : ""}<span class="album-cnt">${alb.count}</span>`;
          row.onclick = () => browseAppleAlbumInGrid(alb.id, alb.title);
          row.addEventListener("contextmenu", (e) => {
            e.preventDefault();
            e.stopPropagation();
            openFolderContextMenu(e.clientX, e.clientY, albKey, alb.title);
          });
          sub.appendChild(row);
        });
        apWrap.appendChild(sub);
      }
      el.folderTreeBody.appendChild(apWrap);
    } else if (state.hasWindowsICloudPhotos) {
      const icRow = document.createElement("div");
      const icActive = state.currentFolder && state.windowsICloudPhotosDir && state.currentFolder === state.windowsICloudPhotosDir;
      icRow.className = "ft-row apple-item" + (icActive ? " active" : "");
      icRow.innerHTML = `<span class="ft-chevron leaf">▸</span>${ftIconSvg("apple")}<span class="ft-label">iCloud Photos</span>`;
      icRow.onclick = () => {
        if (state.windowsICloudPhotosDir) browseFolderPath(state.windowsICloudPhotosDir);
      };
      el.folderTreeBody.appendChild(icRow);
    }

    // 2. Yêu thích kiểu Finder
    if (ftState.favorites.length) {
      const favTitle = document.createElement("div");
      favTitle.className = "ft-section-title";
      favTitle.textContent = "Yêu thích";
      el.folderTreeBody.appendChild(favTitle);
      ftState.favorites.forEach((fav) => el.folderTreeBody.appendChild(renderFolderTreeNode(fav, 0)));
    }

    // 3. Ổ đĩa / Thiết bị
    if (ftState.volumes.length) {
      const volTitle = document.createElement("div");
      volTitle.className = "ft-section-title";
      volTitle.textContent = "Thiết bị";
      el.folderTreeBody.appendChild(volTitle);
      ftState.volumes.forEach((vol) => el.folderTreeBody.appendChild(renderFolderTreeNode(vol, 0)));
    }
  }

  function renderFolderBreadcrumb() {
    if (!el.folderBar || !el.folderBreadcrumb) return;
    if (!state.currentFolder || state.mode !== "edit") {
      el.folderBar.classList.add("hidden");
      if (el.gridLoadMoreWrap) el.gridLoadMoreWrap.classList.add("hidden");
      return;
    }
    el.folderBar.classList.remove("hidden");

    if (el.btnSetDefaultFolder) {
      const isDef = isDefaultStartupFolder(state.currentFolder);
      el.btnSetDefaultFolder.classList.toggle("active", isDef);
      el.btnSetDefaultFolder.textContent = isDef ? "★ Mặc định" : "☆ Đặt mặc định";
      el.btnSetDefaultFolder.title = isDef
        ? "Đang là thư mục mở mặc định (bấm để bỏ)"
        : "Đặt thư mục hiện tại làm thư mục mặc định mỗi khi mở ứng dụng";
    }

    // Chế độ duyệt trực tiếp thư viện Apple Photos trên lưới chính
    if (state.currentFolder.startsWith("apple_photos://")) {
      const isMore = apBrowse.total > state.documents.length;
      el.folderCountBadge.textContent =
        apBrowse.total > state.documents.length
          ? `${state.documents.length} / ${apBrowse.total} ảnh`
          : `${state.documents.length} ảnh`;
      el.folderBreadcrumb.innerHTML = "";
      const rootBtn = document.createElement("button");
      rootBtn.type = "button";
      rootBtn.className = "bc-btn";
      rootBtn.textContent = "Apple Photos";
      rootBtn.onclick = () => browseAppleAlbumInGrid("all", "Tất cả ảnh");
      el.folderBreadcrumb.appendChild(rootBtn);

      const sep = document.createElement("span");
      sep.className = "bc-sep";
      sep.textContent = "›";
      el.folderBreadcrumb.appendChild(sep);

      const curBtn = document.createElement("button");
      curBtn.type = "button";
      curBtn.className = "bc-btn current";
      curBtn.textContent = apBrowse.activeAlbumTitle || "Tất cả ảnh";
      el.folderBreadcrumb.appendChild(curBtn);

      if (el.gridLoadMoreWrap && el.btnGridLoadMore) {
        el.gridLoadMoreWrap.classList.toggle("hidden", !isMore);
        el.btnGridLoadMore.disabled = apBrowse.loading;
        el.btnGridLoadMore.textContent = apBrowse.loading
          ? "Đang tải thêm ảnh…"
          : `Tải thêm ảnh (${state.documents.length} / ${apBrowse.total})`;
      }
      return;
    }

    if (el.gridLoadMoreWrap) el.gridLoadMoreWrap.classList.add("hidden");
    el.folderCountBadge.textContent = `${state.documents.length} ảnh`;

    const raw = state.currentFolder;
    const isWin = raw.includes("\\") || /^[A-Za-z]:/.test(raw);
    const sep = isWin ? "\\" : "/";
    const parts = raw.split(/[\\/]+/).filter(Boolean);
    const crumbs = [];

    if (isWin) {
      let acc = "";
      parts.forEach((p, idx) => {
        acc = idx === 0 ? `${p}\\` : `${acc}${acc.endsWith("\\") ? "" : "\\"}${p}`;
        crumbs.push({ label: p, path: acc });
      });
    } else {
      let acc = "";
      parts.forEach((p) => {
        acc += `/${p}`;
        crumbs.push({ label: p, path: acc });
      });
      if (!crumbs.length) crumbs.push({ label: "/", path: "/" });
    }

    // Chỉ hiện tối đa 5 cấp cuối cho gọn gàng như Finder
    const displayCrumbs = crumbs.length > 5 ? crumbs.slice(-5) : crumbs;
    el.folderBreadcrumb.innerHTML = "";
    displayCrumbs.forEach((c, idx) => {
      if (idx > 0) {
        const s = document.createElement("span");
        s.className = "bc-sep";
        s.textContent = "›";
        el.folderBreadcrumb.appendChild(s);
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "bc-btn" + (idx === displayCrumbs.length - 1 ? " current" : "");
      btn.textContent = c.label;
      btn.title = c.path;
      btn.onclick = () => browseFolderPath(c.path);
      el.folderBreadcrumb.appendChild(btn);
    });
  }

  async function browseFolderPath(folderPath, { force = false, silent = false } = {}) {
    if (!folderPath) return;
    if (!force && state.documents.some((d) => d.dirty)) {
      const dirtyCnt = state.documents.filter((d) => d.dirty).length;
      const ok = await showConfirmModal(
        "Chuyển sang thư mục khác?",
        `Có ${dirtyCnt} ảnh đã chỉnh sửa nhưng chưa lưu. Chuyển thư mục sẽ bỏ các thay đổi chưa lưu này.`,
        "Chuyển thư mục"
      );
      if (!ok) return;
    }

    try {
      const data = await api("/api/fs/browse", { path: folderPath }, silent ? "" : "Đang mở thư mục…");
      state.mode = "edit";
      state.viewMode = "grid";
      state.zoom = 1;
      state.panX = 0;
      state.panY = 0;
      state.compareOriginal = false;
      state.checkedIds.clear();
      state.pdfSelectedIds.clear();
      state.pdfEmptyExplicit = false;
      if (data.documents && data.documents.length) {
        state.checkedIds.add(data.documents[0].id);
        state.lastCheckedIdx = 0;
      }
      try {
        localStorage.setItem("piccrop_last_folder", data.currentFolder || folderPath);
      } catch {}
      applyServerState(data, !silent);
      renderFolderTree();
    } catch (err) {
      if (!silent) showToast(err.message || "Không mở được thư mục.");
    }
  }

  async function initFolderTree(autoBrowseIfEmpty = false) {
    try {
      const roots = await api("/api/fs/roots");
      ftState.favorites = roots.favorites || [];
      ftState.volumes = roots.volumes || [];
      ftState.home = roots.home || "";
      if (roots.savedDefaultFolder !== undefined) {
        state.settings.defaultFolder = roots.savedDefaultFolder || null;
        state.settings.defaultFolderLabel = roots.savedDefaultFolderLabel || "";
      }
      renderFolderTree();

      if (autoBrowseIfEmpty && state.documents.length === 0) {
        const savedDefault = roots.savedDefaultFolder || "";
        if (savedDefault && savedDefault.startsWith("apple_photos://")) {
          if (hasNativeApplePhotos()) {
            const albId = savedDefault.slice("apple_photos://".length) || "all";
            const albTitle = roots.savedDefaultFolderLabel || (albId === "all" ? "Tất cả ảnh" : "Apple Photos");
            apBrowse.expanded = true;
            apBrowse.pendingAutoBrowse = false;
            window.webkit.messageHandlers.nativeBridge.postMessage({ action: "applePhotosRequestAlbums" });
            browseAppleAlbumInGrid(albId, albTitle);
            renderFolderTree();
            return;
          }
          if (state.windowsICloudPhotosDir) {
            await browseFolderPath(state.windowsICloudPhotosDir, { force: true, silent: true });
            return;
          }
        }
        let lastFolder = "";
        try {
          lastFolder = localStorage.getItem("piccrop_last_folder") || "";
        } catch {}
        const target = savedDefault || lastFolder || roots.defaultFolder || "";
        if (target) {
          await browseFolderPath(target, { force: true, silent: true });
          if (!state.currentFolder && roots.defaultFolder && target !== roots.defaultFolder) {
            await browseFolderPath(roots.defaultFolder, { force: true, silent: true });
          }
        }
      }
    } catch {}
  }

  // ------------------------------------------------------------------
  // Tích hợp Apple Photos (macOS PhotoKit) & Google Photos (Picker API)
  // ------------------------------------------------------------------

  const apBrowse = {
    expanded: false,
    albums: [],
    activeAlbumId: null,
    activeAlbumTitle: "Tất cả ảnh",
    total: 0,
    loading: false,
    pendingAutoBrowse: false,
    pendingAppend: false,
  };

  let appleHydrateResolver = null;

  async function ensureAppleDocsHydrated(docs) {
    if (!hasNativeApplePhotos() || !docs || !docs.length) return;
    const needed = docs.filter((d) => d && d.source === "apple_photos" && !d.hydrated && d.externalId);
    if (!needed.length) return;

    setBusy(true, needed.length > 1 ? `Đang tải ảnh gốc (${needed.length} ảnh Apple Photos)…` : "Đang tải ảnh gốc từ Apple Photos…");
    try {
      const exported = await new Promise((resolve) => {
        appleHydrateResolver = resolve;
        window.webkit.messageHandlers.nativeBridge.postMessage({
          action: "applePhotosHydrateAssets",
          items: needed.map((d) => ({ docId: d.id, assetId: d.externalId })),
        });
      });
      if (exported && exported.length) {
        const data = await api("/api/apple-photos/hydrate", { items: exported });
        applyServerState(data, false);
      }
    } finally {
      appleHydrateResolver = null;
      setBusy(false);
    }
  }

  window.__onApplePhotosHydrated = (payload) => {
    const fn = appleHydrateResolver;
    appleHydrateResolver = null;
    if (fn) fn(payload?.items || []);
  };

  function openApplePhotosDirect() {
    if (!hasNativeApplePhotos()) {
      if (state.windowsICloudPhotosDir) {
        browseFolderPath(state.windowsICloudPhotosDir);
        return;
      }
      showToast("Duyệt thư viện Apple Photos trực tiếp khả dụng trên macOS (hoặc cài iCloud for Windows).");
      return;
    }
    apBrowse.expanded = true;
    if (apBrowse.albums.length) {
      const first = apBrowse.albums[0];
      browseAppleAlbumInGrid(first.id, first.title);
      renderFolderTree();
      return;
    }
    apBrowse.pendingAutoBrowse = true;
    setBusy(true, "Đang kết nối Apple Photos…");
    window.webkit.messageHandlers.nativeBridge.postMessage({ action: "applePhotosRequestAlbums" });
  }

  async function browseAppleAlbumInGrid(albumId, albumTitle, { append = false } = {}) {
    if (!hasNativeApplePhotos()) return;
    if (!append && state.documents.some((d) => d.dirty)) {
      const dirtyCnt = state.documents.filter((d) => d.dirty).length;
      const ok = await showConfirmModal(
        "Chuyển sang album khác?",
        `Có ${dirtyCnt} ảnh đã chỉnh sửa nhưng chưa lưu. Chuyển album sẽ bỏ các thay đổi chưa lưu này.`,
        "Chuyển album"
      );
      if (!ok) return;
    }
    apBrowse.activeAlbumId = albumId;
    apBrowse.activeAlbumTitle = albumTitle || "Apple Photos";
    apBrowse.loading = true;
    apBrowse.pendingAppend = !!append;
    const offset = append ? state.documents.length : 0;
    if (!append) {
      setBusy(true, `Đang tải ${apBrowse.activeAlbumTitle}…`);
    } else if (el.btnGridLoadMore) {
      el.btnGridLoadMore.disabled = true;
      el.btnGridLoadMore.textContent = "Đang tải thêm ảnh…";
    }
    window.webkit.messageHandlers.nativeBridge.postMessage({
      action: "applePhotosFetchAssets",
      albumId,
      offset,
      limit: 60,
    });
  }

  const apState = {
    albums: [],
    activeAlbumId: "all",
    assets: [],
    total: 0,
    selectedIds: new Set(),
    lastSelectedIdx: -1,
    loading: false,
  };

  function hasNativeApplePhotos() {
    return !!window.webkit?.messageHandlers?.nativeBridge;
  }

  function syncCloudButtonsVisibility() {
    const showApple = hasNativeApplePhotos() || state.hasWindowsICloudPhotos;
    const appleLabel = hasNativeApplePhotos() ? "Apple Photos" : "iCloud Photos";
    if (el.btnEmptyApplePhotos) {
      el.btnEmptyApplePhotos.classList.toggle("hidden", !showApple);
      el.btnEmptyApplePhotos.textContent = appleLabel;
    }
    if (el.lnkGridApplePhotos) {
      el.lnkGridApplePhotos.classList.toggle("hidden", !showApple);
      el.lnkGridApplePhotos.textContent = `• ${appleLabel}`;
    }
  }

  function updateApplePhotosFooter() {
    const n = apState.selectedIds.size;
    el.btnAppleOpenSelected.disabled = n === 0;
    el.btnAppleAddSelected.disabled = n === 0;
    el.btnAppleDeleteAssets.disabled = n === 0;
    el.btnAppleOpenSelected.textContent = n > 0 ? `Mở ${n} ảnh` : "Mở ảnh đã chọn";
    el.btnAppleAddSelected.textContent = n > 0 ? `Thêm ${n} ảnh` : "Thêm vào danh sách";
  }

  function renderAppleAlbums() {
    el.appleAlbumsList.innerHTML = "";
    apState.albums.forEach((alb) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "album-btn" + (alb.id === apState.activeAlbumId ? " active" : "");
      btn.innerHTML = `<span class="album-title">${escapeHtml(alb.title)}</span><span class="album-cnt">${alb.count}</span>`;
      btn.onclick = () => {
        if (apState.activeAlbumId === alb.id && apState.assets.length) return;
        apState.activeAlbumId = alb.id;
        apState.assets = [];
        apState.selectedIds.clear();
        apState.lastSelectedIdx = -1;
        renderAppleAlbums();
        requestAppleAssets(alb.id, 0);
      };
      el.appleAlbumsList.appendChild(btn);
    });
  }

  function renderAppleAssetsGrid() {
    el.applePhotosGrid.innerHTML = "";
    if (!apState.assets.length && !apState.loading) {
      el.applePhotosStatus.textContent = "Album này chưa có hình ảnh nào.";
      el.applePhotosStatus.classList.remove("hidden");
    } else if (!apState.loading) {
      el.applePhotosStatus.classList.add("hidden");
    }

    apState.assets.forEach((asset, idx) => {
      const card = document.createElement("div");
      card.className = "ap-card" + (apState.selectedIds.has(asset.id) ? " selected" : "");
      card.dataset.assetId = asset.id;
      card.title = `${asset.filename} (${asset.width}×${asset.height}) — Nhấp chọn nhiều • Nhấp đúp mở ngay`;
      card.innerHTML = `
        <div class="ap-thumb-wrap">
          ${asset.thumbDataUrl ? `<img src="${asset.thumbDataUrl}" alt="" draggable="false" />` : ""}
          <button type="button" class="ap-fav-btn${asset.isFavorite ? " fav" : ""}" title="${asset.isFavorite ? "Bỏ Yêu thích" : "Đánh dấu Yêu thích"}">♥</button>
        </div>
        <div class="ap-name">${escapeHtml(asset.filename)}</div>
      `;

      const favBtn = card.querySelector(".ap-fav-btn");
      favBtn.onclick = (e) => {
        e.stopPropagation();
        const nextFav = !asset.isFavorite;
        asset.isFavorite = nextFav;
        favBtn.classList.toggle("fav", nextFav);
        window.webkit?.messageHandlers?.nativeBridge?.postMessage({
          action: "applePhotosToggleFavorite",
          assetId: asset.id,
          isFavorite: nextFav,
        });
      };

      card.addEventListener("click", (e) => {
        if (e.target.closest(".ap-fav-btn")) return;
        if (e.shiftKey && apState.lastSelectedIdx >= 0) {
          const lo = Math.min(apState.lastSelectedIdx, idx);
          const hi = Math.max(apState.lastSelectedIdx, idx);
          if (!(e.metaKey || e.ctrlKey)) apState.selectedIds.clear();
          for (let i = lo; i <= hi; i++) apState.selectedIds.add(apState.assets[i].id);
        } else if (e.metaKey || e.ctrlKey) {
          if (apState.selectedIds.has(asset.id)) apState.selectedIds.delete(asset.id);
          else apState.selectedIds.add(asset.id);
          apState.lastSelectedIdx = idx;
        } else {
          apState.selectedIds.clear();
          apState.selectedIds.add(asset.id);
          apState.lastSelectedIdx = idx;
        }
        el.applePhotosGrid.querySelectorAll(".ap-card").forEach((c) => {
          c.classList.toggle("selected", apState.selectedIds.has(c.dataset.assetId));
        });
        updateApplePhotosFooter();
      });

      card.addEventListener("dblclick", (e) => {
        if (e.target.closest(".ap-fav-btn")) return;
        e.preventDefault();
        e.stopPropagation();
        importApplePhotos([asset.id], state.documents.length === 0);
      });

      el.applePhotosGrid.appendChild(card);
    });

    el.applePhotosMoreWrap.classList.toggle("hidden", apState.assets.length >= apState.total || apState.loading);
    updateApplePhotosFooter();
  }

  function requestAppleAssets(albumId, offset) {
    apState.loading = true;
    if (offset === 0) {
      el.applePhotosGrid.innerHTML = "";
      el.applePhotosStatus.textContent = "Đang tải ảnh từ Apple Photos…";
      el.applePhotosStatus.classList.remove("hidden");
      el.applePhotosMoreWrap.classList.add("hidden");
    } else {
      el.btnApplePhotosMore.disabled = true;
      el.btnApplePhotosMore.textContent = "Đang tải thêm…";
    }
    window.webkit?.messageHandlers?.nativeBridge?.postMessage({
      action: "applePhotosFetchAssets",
      albumId,
      offset,
      limit: 48,
    });
  }

  function importApplePhotos(assetIds, replace) {
    if (!assetIds.length) return;
    closeApplePhotosModal();
    setBusy(true, `Đang tải ${assetIds.length} ảnh từ Apple Photos…`);
    window.webkit?.messageHandlers?.nativeBridge?.postMessage({
      action: "applePhotosImportAssets",
      assetIds,
      replace: !!replace,
    });
  }

  async function openApplePhotosLibrary() {
    hideContextMenu();
    if (hasNativeApplePhotos()) {
      openApplePhotosDirect();
      return;
    }
    if (state.windowsICloudPhotosDir) {
      await browseFolderPath(state.windowsICloudPhotosDir);
      return;
    }
    showToast("Quản lý thư viện Apple Photos khả dụng trên macOS (hoặc cài iCloud for Windows).");
  }

  function closeApplePhotosModal() {
    el.applePhotosModalBackdrop.classList.add("hidden");
  }

  async function saveTargetsToApplePhotos() {
    if (!hasNativeApplePhotos()) {
      showToast("Lưu trực tiếp vào Apple Photos chỉ hỗ trợ trên macOS.");
      return;
    }
    const targets = getSaveTargetDocs();
    if (!targets.length) {
      showToast("Hãy chọn ít nhất 1 ảnh để lưu vào Apple Photos.");
      return;
    }
    await ensureAppleDocsHydrated(targets);
    const res = await api(
      "/api/export-temp-images",
      { targetIds: targets.map((d) => d.id) },
      `Đang chuẩn bị lưu ${targets.length} ảnh vào Apple Photos…`
    );
    if (!res.paths || !res.paths.length) return;
    setBusy(true, `Đang lưu ${res.paths.length} ảnh vào Apple Photos…`);
    window.webkit.messageHandlers.nativeBridge.postMessage({
      action: "applePhotosSaveImages",
      paths: res.paths,
    });
  }

  window.__onApplePhotosAlbums = (payload) => {
    setBusy(false);
    apState.loading = false;
    if (!payload || !payload.authorized) {
      showToast(payload?.error || "Chưa được cấp quyền truy cập Apple Photos.");
      return;
    }
    apBrowse.albums = payload.albums || [];
    apBrowse.expanded = true;
    renderFolderTree();
    if (apBrowse.pendingAutoBrowse && apBrowse.albums.length) {
      apBrowse.pendingAutoBrowse = false;
      const first = apBrowse.albums[0];
      browseAppleAlbumInGrid(first.id, first.title);
    }
  };

  window.__onApplePhotosAssets = async (payload) => {
    apBrowse.loading = false;
    setBusy(false);
    if (!payload || payload.albumId !== apBrowse.activeAlbumId) return;
    apBrowse.total = payload.total || 0;
    const append = !!apBrowse.pendingAppend;
    apBrowse.pendingAppend = false;

    const data = await api("/api/apple-photos/browse-album", {
      albumId: payload.albumId,
      albumTitle: apBrowse.activeAlbumTitle,
      assets: payload.assets || [],
      append,
    });
    if (!append) {
      state.mode = "edit";
      state.viewMode = "grid";
      state.zoom = 1;
      state.panX = 0;
      state.panY = 0;
      state.compareOriginal = false;
      state.checkedIds.clear();
      state.pdfSelectedIds.clear();
      state.pdfEmptyExplicit = false;
      if (data.documents && data.documents.length) {
        state.checkedIds.add(data.documents[0].id);
        state.lastCheckedIdx = 0;
      }
    }
    applyServerState(data, false);
    renderFolderTree();
  };

  window.__onApplePhotosImported = async (payload) => {
    try {
      const items = payload?.items || [];
      if (!items.length) {
        setBusy(false);
        showToast("Không tải được ảnh từ Apple Photos.");
        return;
      }
      const data = await api(
        "/api/apple-photos/import-paths",
        { items, replace: !!payload.replace },
        `Đang nạp ${items.length} ảnh từ Apple Photos…`
      );
      state.zoom = 1;
      state.panX = 0;
      state.panY = 0;
      state.compareOriginal = false;
      state.viewMode = "grid";
      if (payload.replace || state.checkedIds.size === 0) {
        state.checkedIds.clear();
        if (data.documents && data.documents.length) {
          const selIdx = Math.max(0, data.selectedIndex);
          state.checkedIds.add((data.documents[selIdx] || data.documents[0]).id);
          state.lastCheckedIdx = selIdx;
        }
      }
      applyServerState(data, true);
    } finally {
      setBusy(false);
    }
  };

  window.__onApplePhotosSaved = (payload) => {
    setBusy(false);
    if (payload?.error) {
      showToast(payload.error);
    } else if (payload?.savedCount > 0) {
      showToast(`Đã lưu ${payload.savedCount} ảnh vào thư viện Apple Photos.`);
    }
  };

  window.__onApplePhotosMutated = async (payload) => {
    if (!payload) return;
    if (!payload.success) {
      if (payload.error) showToast(payload.error);
      return;
    }
    if (payload.action === "delete") {
      const removedSet = new Set(payload.assetIds || []);
      const docIdsToDrop = state.documents
        .filter((d) => d.source === "apple_photos" && d.externalId && removedSet.has(d.externalId))
        .map((d) => d.id);
      if (docIdsToDrop.length) {
        const data = await api("/api/remove-many", { ids: docIdsToDrop });
        docIdsToDrop.forEach((id) => state.checkedIds.delete(id));
        apBrowse.total = Math.max(0, apBrowse.total - removedSet.size);
        applyServerState(data, false);
      }
      showToast(`Đã chuyển ${removedSet.size} ảnh vào mục Đã xóa gần đây trong Apple Photos.`);
    } else if (payload.action === "favorite") {
      showToast(payload.isFavorite ? "Đã đánh dấu Yêu thích trong Apple Photos." : "Đã bỏ Yêu thích trong Apple Photos.");
    }
  };

  window.__openApplePhotos = openApplePhotosLibrary;
  window.__saveToApplePhotos = saveTargetsToApplePhotos;

  function bindEvents() {
    setupWinMenuBar();
    syncCloudButtonsVisibility();

    if (el.btnEmptyApplePhotos) el.btnEmptyApplePhotos.onclick = openApplePhotosLibrary;
    if (el.lnkGridApplePhotos) el.lnkGridApplePhotos.onclick = openApplePhotosLibrary;

    if (el.btnGridLoadMore) {
      el.btnGridLoadMore.onclick = () => {
        if (apBrowse.activeAlbumId && !apBrowse.loading) {
          browseAppleAlbumInGrid(apBrowse.activeAlbumId, apBrowse.activeAlbumTitle, { append: true });
        }
      };
    }

    // Cây thư mục duyệt ảnh kiểu Finder
    if (el.btnToggleFolderSidebar) {
      el.btnToggleFolderSidebar.onclick = () => {
        state.folderSidebarCollapsed = !state.folderSidebarCollapsed;
        syncFolderSidebarVisibility();
      };
    }
    if (el.btnRefreshFolder) {
      el.btnRefreshFolder.onclick = () => {
        ftState.childrenCache.clear();
        if (state.currentFolder && state.currentFolder.startsWith("apple_photos://") && apBrowse.activeAlbumId) {
          browseAppleAlbumInGrid(apBrowse.activeAlbumId, apBrowse.activeAlbumTitle, { append: false });
        } else if (state.currentFolder) {
          browseFolderPath(state.currentFolder, { force: false });
        } else {
          initFolderTree(false);
        }
      };
    }
    if (el.btnSetDefaultFolder) {
      el.btnSetDefaultFolder.onclick = () => {
        if (!state.currentFolder) return;
        if (isDefaultStartupFolder(state.currentFolder)) {
          setDefaultStartupFolder("", "");
        } else {
          const lbl = state.currentFolder.startsWith("apple_photos://")
            ? apBrowse.activeAlbumTitle || "Apple Photos"
            : state.currentFolder.split(/[\\/]/).filter(Boolean).pop() || state.currentFolder;
          setDefaultStartupFolder(state.currentFolder, lbl);
        }
      };
    }
    if (el.btnPickBrowseFolder) {
      el.btnPickBrowseFolder.onclick = async () => {
        const data = await api("/api/fs/pick-folder", {}, "Đang mở thư mục…");
        if (data.cancelled) return;
        state.mode = "edit";
        state.viewMode = "grid";
        state.checkedIds.clear();
        if (data.documents && data.documents.length) {
          state.checkedIds.add(data.documents[0].id);
          state.lastCheckedIdx = 0;
        }
        try {
          if (data.currentFolder) localStorage.setItem("piccrop_last_folder", data.currentFolder);
        } catch {}
        applyServerState(data, true);
        renderFolderTree();
      };
    }

    // Sự kiện hộp thoại Apple Photos
    el.btnCloseApplePhotos.onclick = closeApplePhotosModal;
    el.btnCancelApplePhotos.onclick = closeApplePhotosModal;
    el.applePhotosModalBackdrop.onclick = (e) => {
      if (e.target === el.applePhotosModalBackdrop) closeApplePhotosModal();
    };
    el.btnApplePhotosMore.onclick = () => requestAppleAssets(apState.activeAlbumId, apState.assets.length);
    el.btnAppleOpenSelected.onclick = () => importApplePhotos([...apState.selectedIds], true);
    el.btnAppleAddSelected.onclick = () => importApplePhotos([...apState.selectedIds], false);
    el.btnAppleDeleteAssets.onclick = () => {
      const ids = [...apState.selectedIds];
      if (!ids.length) return;
      window.webkit?.messageHandlers?.nativeBridge?.postMessage({
        action: "applePhotosDeleteAssets",
        assetIds: ids,
      });
    };

    // Đóng menu chuột phải khi click ra ngoài
    window.addEventListener("mousedown", (e) => {
      if (!el.imgContextMenu.classList.contains("hidden") && !e.target.closest("#imgContextMenu")) {
        hideContextMenu();
      }
    });

    el.btnToggleInspector.onclick = () => {
      const nextVisible = el.rightInspector.classList.contains("collapsed");
      applyInspectorVisibility(nextVisible);
    };

    el.btnToggleInspector.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const currentlyVisible = !el.rightInspector.classList.contains("collapsed");
      const openVisible = state.settings?.inspectorVisibleOnOpen !== false;
      const items = [
        {
          label: currentlyVisible ? "Ẩn thanh công cụ bên phải" : "Hiện thanh công cụ bên phải",
          action: () => applyInspectorVisibility(!currentlyVisible),
        },
        { sep: true },
        {
          label: (openVisible ? "✓ " : "") + "Hiện thanh công cụ bên phải khi mở ứng dụng",
          action: () => toggleInspectorVisibleOnOpen(),
        },
      ];
      el.imgContextMenu.innerHTML = "";
      items.forEach((it) => {
        if (it.sep) {
          const sep = document.createElement("div");
          sep.className = "ctx-sep";
          el.imgContextMenu.appendChild(sep);
          return;
        }
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ctx-item";
        btn.innerHTML = `<span>${escapeHtml(it.label)}</span>`;
        btn.onclick = (ev) => {
          ev.stopPropagation();
          hideContextMenu();
          it.action();
        };
        el.imgContextMenu.appendChild(btn);
      });
      el.imgContextMenu.classList.remove("hidden");
      const menuRect = el.imgContextMenu.getBoundingClientRect();
      const pad = 10;
      const x = Math.min(e.clientX, Math.max(pad, window.innerWidth - menuRect.width - pad));
      const y = Math.min(e.clientY, Math.max(pad, window.innerHeight - menuRect.height - pad));
      el.imgContextMenu.style.left = `${x}px`;
      el.imgContextMenu.style.top = `${y}px`;
    });

    el.btnTheme.onclick = () => {
      const root = document.documentElement;
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      if (window.webkit?.messageHandlers?.nativeBridge) {
        window.webkit.messageHandlers.nativeBridge.postMessage({ action: "setTheme", theme: next });
      }
    };

    window.addEventListener("contextmenu", (e) => {
      const tag = e.target && e.target.tagName ? e.target.tagName.toUpperCase() : "";
      if (tag !== "INPUT" && tag !== "TEXTAREA") e.preventDefault();
    });

    const topbar = document.querySelector(".topbar");
    if (topbar) {
      topbar.addEventListener("mousedown", (e) => {
        if (e.button !== 0) return;
        if (e.target.closest("button, input, select, .segmented, .title-pill")) return;
        if (window.webkit?.messageHandlers?.nativeBridge) {
          window.webkit.messageHandlers.nativeBridge.postMessage({ action: "startDrag" });
        }
      });
      topbar.addEventListener("dblclick", (e) => {
        if (e.target.closest("button, input, select, .segmented, .title-pill")) return;
        if (window.webkit?.messageHandlers?.nativeBridge) {
          window.webkit.messageHandlers.nativeBridge.postMessage({ action: "toggleZoom" });
        }
      });
    }

    el.btnEmptyOpen.onclick = () => openFilesDialog(true);
    el.btnClearChecks.onclick = clearAllGridChecks;

    // Cho phép thanh menu macOS gọi trực tiếp mở/thêm ảnh & Print to ...
    window.__openFiles = (replace) => openFilesDialog(!!replace);
    window.__openExportPdf = () => {
      if (!state.documents.length) return;
      if (state.mode !== "pdf") {
        switchMode("pdf");
      }
      openPrintToModal();
    };

    // Thanh trạng thái chỉ hiển thị tên file, kích thước file và kích cỡ ảnh (không sao chép đường dẫn)

    el.modeSegmented.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.onclick = () => switchMode(btn.dataset.mode);
    });

    el.btnUndo.onclick = () => runEdit("undo");
    el.btnRedo.onclick = () => runEdit("redo");
    el.btnCompare.onclick = () => {
      if (!currentDoc()) return;
      state.compareOriginal = !state.compareOriginal;
      renderAll();
    };
    el.btnSave.onclick = handleSaveOverwrite;
    el.btnSaveAs.onclick = handleSaveAs;
    el.btnExportPdf.onclick = openPrintToModal;

    // Hộp thoại Print to ... (In trực tiếp ra máy in hoặc Lưu dưới dạng PDF)
    el.btnClosePrintTo.onclick = closePrintToModal;
    el.btnCancelPrintTo.onclick = closePrintToModal;
    el.printToModalBackdrop.onclick = (e) => {
      if (e.target === el.printToModalBackdrop) closePrintToModal();
    };
    el.btnPrintDirect.onclick = () => {
      closePrintToModal();
      runDirectPrint();
    };
    el.btnPrintSavePdf.onclick = () => {
      closePrintToModal();
      saveAsPdf();
    };

    // Hộp thoại xác nhận & đổi tên
    el.btnConfirmCancel.onclick = () => closeConfirmModal(false);
    el.btnConfirmOk.onclick = () => closeConfirmModal(true);
    el.confirmModalBackdrop.onclick = (e) => {
      if (e.target === el.confirmModalBackdrop) closeConfirmModal(false);
    };

    el.btnCloseRename.onclick = closeRenameModal;
    el.btnCancelRename.onclick = closeRenameModal;
    el.btnConfirmRename.onclick = submitRename;
    el.renameModalBackdrop.onclick = (e) => {
      if (e.target === el.renameModalBackdrop) closeRenameModal();
    };
    el.inpRename.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submitRename();
      } else if (e.key === "Escape") {
        e.preventDefault();
        closeRenameModal();
      }
    });

    // Điều khiển Inspector Chỉnh sửa
    el.rngTolerance.oninput = () => (el.valTolerance.textContent = el.rngTolerance.value);
    el.rngTolerance.onchange = () =>
      api("/api/settings", { cropTolerance: parseInt(el.rngTolerance.value, 10) }).then((d) => applyServerState(d, false));

    el.btnOpenQuadCrop.onclick = enterQuadCropMode;
    el.btnAutoCropSmart.onclick = () => {
      const count = state.viewMode === "grid" ? state.checkedIds.size : currentDoc() ? 1 : 0;
      if (count === 0) {
        showToast("Hãy bấm chọn ít nhất 1 hình ảnh để Crop ảnh tự động.");
        return;
      }
      const label =
        count > 1 ? `Đang Crop ảnh tự động (${count} ảnh)…` : "Đang Crop ảnh tự động…";
      runEdit("auto_crop_smart", { fromOriginal: true }, label);
    };

    el.btnRotCW.onclick = () => runEdit("rotate_cw");
    el.btnFlipH.onclick = () => runEdit("flip_h");
    el.btnFlipV.onclick = () => runEdit("flip_v");
    el.btnDeskew.onclick = () => runEdit("auto_deskew", {}, "Đang cân thẳng trang…");

    el.rngAngle.oninput = () => {
      el.valAngle.textContent = `${parseFloat(el.rngAngle.value).toFixed(1)}°`;
      updateLivePreviewTransform();
    };
    el.btnApplyAngle.onclick = () => {
      const angle = parseFloat(el.rngAngle.value) || 0;
      if (Math.abs(angle) >= 0.1) runEdit("rotate_angle", { angle }, "Đang xoay ảnh…");
    };

    el.btnAutoTune.onclick = () => runEdit("auto_tune", {}, "Đang tối ưu ảnh…");
    el.btnRemoveBg.onclick = () => {
      const count = state.viewMode === "grid" ? state.checkedIds.size : currentDoc() ? 1 : 0;
      if (count === 0) {
        showToast("Hãy bấm chọn ít nhất 1 hình ảnh để xóa nền.");
        return;
      }
      const label = count > 1 ? `Đang xóa nền (${count} ảnh)…` : "Đang xóa nền…";
      runEdit("remove_bg", {}, label);
    };
    document.querySelectorAll(".doc-mode-btn").forEach((btn) => {
      btn.onclick = () => runEdit("doc_mode", { mode: btn.dataset.docMode }, "Đang xử lý chế độ tài liệu…");
    });
    el.btnResetOriginal.onclick = () => runEdit("reset");

    const onAdjInput = () => {
      el.valBright.textContent = `${Math.round(parseFloat(el.rngBright.value) * 100)}%`;
      el.valContrast.textContent = `${Math.round(parseFloat(el.rngContrast.value) * 100)}%`;
      el.valSharp.textContent = `${Math.round(parseFloat(el.rngSharp.value) * 100)}%`;
      el.valSat.textContent = `${Math.round(parseFloat(el.rngSat.value) * 100)}%`;
      updateLivePreviewTransform();
    };
    [el.rngBright, el.rngContrast, el.rngSharp, el.rngSat].forEach((r) => (r.oninput = onAdjInput));

    el.btnApplyAdjust.onclick = () =>
      runEdit(
        "adjust",
        {
          brightness: parseFloat(el.rngBright.value),
          contrast: parseFloat(el.rngContrast.value),
          sharpness: parseFloat(el.rngSharp.value),
          saturation: parseFloat(el.rngSat.value),
        },
        "Đang áp dụng tinh chỉnh…"
      );
    el.btnResetAdjust.onclick = resetLiveSliders;

    // Điều khiển Inspector Ghép ảnh
    el.pdfLayoutGrid.querySelectorAll(".layout-card").forEach((card) => {
      card.onclick = () => selectPdfLayout(parseInt(card.dataset.layout, 10));
    });
    el.selPageSize.onchange = () => {
      state.pdf.pageSize = el.selPageSize.value;
      refreshPdfPreview();
    };
    el.segOrient.querySelectorAll(".mini-seg-btn").forEach((btn) => {
      btn.onclick = () => {
        state.pdf.orientation = btn.dataset.orient;
        el.segOrient.querySelectorAll(".mini-seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        refreshPdfPreview();
      };
    });
    el.btnPdfAddImages.onclick = openPdfAddModal;
    el.btnPdfRemoveSelected.onclick = () => {
      const targets = getPdfTargetDocs();
      if (!targets.length) return;
      if (state.pdfSelectedIds.size > 0) {
        removeIdsFromPdfOrder([...state.pdfSelectedIds]);
        return;
      }
      const cur = currentDoc();
      if (cur && targets.some((d) => d.id === cur.id)) {
        removeIdsFromPdfOrder([cur.id]);
      }
    };
    el.btnClosePdfAdd.onclick = closePdfAddModal;
    el.btnCancelPdfAdd.onclick = closePdfAddModal;
    el.btnConfirmPdfAdd.onclick = confirmPdfAddImages;
    el.pdfAddModalBackdrop.onclick = (e) => {
      if (e.target === el.pdfAddModalBackdrop) closePdfAddModal();
    };

    el.btnPdfPrevPage.onclick = () => {
      if (state.pdf.pageIndex > 0) {
        state.pdf.pageIndex--;
        refreshPdfPreview();
      }
    };
    el.btnPdfNextPage.onclick = () => {
      const total = Math.max(1, state.pdf.totalPages);
      if (state.pdf.pageIndex < total - 1) {
        state.pdf.pageIndex++;
        refreshPdfPreview();
      }
    };
    el.segDpi.querySelectorAll(".mini-seg-btn").forEach((btn) => {
      btn.onclick = () => {
        state.pdf.dpi = parseInt(btn.dataset.dpi, 10);
        el.segDpi.querySelectorAll(".mini-seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      };
    });
    el.segFit.querySelectorAll(".mini-seg-btn").forEach((btn) => {
      btn.onclick = () => {
        state.pdf.fitMode = btn.dataset.fit;
        el.segFit.querySelectorAll(".mini-seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        refreshPdfPreview();
      };
    });
    el.rngMargin.oninput = () => {
      state.pdf.marginMm = parseFloat(el.rngMargin.value);
      el.valMargin.textContent = `${state.pdf.marginMm} mm`;
    };
    el.rngMargin.onchange = refreshPdfPreview;
    el.rngSpacing.oninput = () => {
      state.pdf.spacingMm = parseFloat(el.rngSpacing.value);
      el.valSpacing.textContent = `${state.pdf.spacingMm} mm`;
    };
    el.rngSpacing.onchange = refreshPdfPreview;
    el.chkAutoRotateCell.onchange = () => {
      state.pdf.autoRotateCell = el.chkAutoRotateCell.checked;
      refreshPdfPreview();
    };
    el.chkDrawBorder.onchange = () => {
      state.pdf.drawBorder = el.chkDrawBorder.checked;
      refreshPdfPreview();
    };
    el.chkPageNumbers.onchange = () => {
      state.pdf.showPageNumbers = el.chkPageNumbers.checked;
      refreshPdfPreview();
    };

    // Phím tắt hệ thống
    window.addEventListener("keydown", (e) => {
      const mod = e.metaKey || e.ctrlKey;
      const tag = e.target && e.target.tagName ? e.target.tagName.toUpperCase() : "";
      const inInput = tag === "INPUT" || tag === "TEXTAREA";

      if (activeWinMenu && e.key === "Escape") {
        e.preventDefault();
        closeWinMenu();
        return;
      }

      if (!el.applePhotosModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closeApplePhotosModal();
        }
        return;
      }

      if (!el.aboutModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape" || e.key === "Enter") {
          e.preventDefault();
          closeAboutModal();
        }
        return;
      }

      if (!el.imgContextMenu.classList.contains("hidden") && e.key === "Escape") {
        e.preventDefault();
        hideContextMenu();
        return;
      }

      if (!el.confirmModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closeConfirmModal(false);
        } else if (e.key === "Enter") {
          e.preventDefault();
          closeConfirmModal(true);
        }
        return;
      }

      if (!el.renameModalBackdrop.classList.contains("hidden")) {
        return;
      }

      if (!el.printToModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closePrintToModal();
        }
        return;
      }

      if (!el.pdfAddModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closePdfAddModal();
        } else if (e.key === "Enter" && !el.btnConfirmPdfAdd.disabled) {
          e.preventDefault();
          confirmPdfAddImages();
        }
        return;
      }

      const keyLow = e.key.toLowerCase();

      if (mod && keyLow === "o") {
        e.preventDefault();
        openFilesDialog(!e.shiftKey);
      } else if (e.key === "F2" && !inInput && currentDoc() && !state.quadCrop.active) {
        e.preventDefault();
        openRenameModal(currentDoc());
      } else if (mod && keyLow === "a" && !inInput && state.mode === "edit" && state.viewMode === "grid" && state.documents.length) {
        e.preventDefault();
        selectAllGridChecks();
      } else if (mod && e.shiftKey && keyLow === "s") {
        e.preventDefault();
        if (getSaveTargetDocs().length) handleSaveAs();
      } else if (mod && keyLow === "s") {
        e.preventDefault();
        if (getSaveTargetDocs().length) handleSaveOverwrite();
      } else if (mod && e.shiftKey && keyLow === "z") {
        e.preventDefault();
        if (!el.btnRedo.disabled) runEdit("redo");
      } else if (mod && keyLow === "z") {
        e.preventDefault();
        if (!el.btnUndo.disabled) runEdit("undo");
      } else if (mod && keyLow === "y") {
        e.preventDefault();
        if (!el.btnRedo.disabled) runEdit("redo");
      } else if (mod && keyLow === "t" && !inInput && !state.quadCrop.active && state.mode === "edit" && state.documents.length) {
        e.preventDefault();
        el.btnAutoCropSmart.click();
      } else if (mod && keyLow === "k" && !inInput && !state.quadCrop.active && currentDoc()) {
        e.preventDefault();
        enterQuadCropMode();
      } else if (mod && keyLow === "d" && !inInput) {
        e.preventDefault();
        el.btnTheme.click();
      } else if (mod && keyLow === "b" && !inInput) {
        e.preventDefault();
        el.btnToggleFolderSidebar?.click();
      } else if (mod && e.key === "\\" && !inInput) {
        e.preventDefault();
        el.btnToggleInspector.click();
      } else if (mod && keyLow === "p" && !inInput && state.documents.length) {
        e.preventDefault();
        if (state.mode !== "pdf") switchMode("pdf");
        openPrintToModal();
      } else if (mod && keyLow === "e") {
        e.preventDefault();
        if (state.documents.length) switchMode("pdf");
      } else if (mod && keyLow === "0") {
        e.preventDefault();
        if (state.viewMode === "grid") {
          setGridTileSize(190);
        } else {
          setZoom(1);
        }
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "pdf" && (e.key === "Delete" || e.key === "Backspace")) {
        const targets = getPdfTargetDocs();
        if (targets.length) {
          e.preventDefault();
          if (state.pdfSelectedIds.size > 0) {
            removeIdsFromPdfOrder([...state.pdfSelectedIds]);
          } else {
            const cur = currentDoc();
            if (cur && targets.some((d) => d.id === cur.id)) {
              removeIdsFromPdfOrder([cur.id]);
            }
          }
        }
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "edit" && currentDoc() && keyLow === "r") {
        e.preventDefault();
        runEdit("rotate_cw");
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "edit" && currentDoc() && keyLow === "h") {
        e.preventDefault();
        runEdit("flip_h");
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "edit" && currentDoc() && keyLow === "v") {
        e.preventDefault();
        runEdit("flip_v");
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "edit" && currentDoc() && keyLow === "c") {
        e.preventDefault();
        enterQuadCropMode();
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "edit" && currentDoc() && keyLow === "t") {
        e.preventDefault();
        runEdit("auto_tune", {}, "Đang tối ưu ảnh…");
      } else if (!mod && !inInput && !state.quadCrop.active && state.mode === "edit" && state.viewMode === "single" && currentDoc() && e.code === "Space") {
        e.preventDefault();
        state.compareOriginal = !state.compareOriginal;
        renderAll();
      } else if (!mod && !inInput && !state.quadCrop.active && state.documents.length && (e.key === "+" || e.key === "=")) {
        e.preventDefault();
        if (state.mode === "edit" && state.viewMode === "grid") setGridTileSize(state.gridTileSize + 36);
        else adjustZoom(1.18);
      } else if (!mod && !inInput && !state.quadCrop.active && state.documents.length && e.key === "-") {
        e.preventDefault();
        if (state.mode === "edit" && state.viewMode === "grid") setGridTileSize(state.gridTileSize - 36);
        else adjustZoom(0.84);
      } else if ((e.key === "Backspace" || e.key === "Delete") && !inInput && !state.quadCrop.active && state.mode === "edit" && state.documents.length) {
        e.preventDefault();
        deleteDocsFromComputer();
      } else if (e.key === "Enter" && state.quadCrop.active) {
        e.preventDefault();
        applyQuadCrop();
      } else if (e.key === "Escape" && state.quadCrop.active) {
        e.preventDefault();
        exitQuadCropMode();
      } else if (e.key === "Escape" && state.mode === "edit" && state.viewMode === "single") {
        e.preventDefault();
        exitSingleView();
      } else if (e.key === "Escape" && state.mode === "edit" && state.viewMode === "grid" && state.checkedIds.size > 0) {
        e.preventDefault();
        clearAllGridChecks();
      } else if (e.key === "Enter" && state.mode === "edit" && state.viewMode === "grid" && currentDoc()) {
        if (!inInput && tag !== "BUTTON") {
          e.preventDefault();
          enterSingleView();
        }
      } else if (e.key === "ArrowLeft" && state.mode === "edit" && !state.quadCrop.active) {
        if (!inInput) stepSelectedImage(-1, state.viewMode === "single");
      } else if (e.key === "ArrowRight" && state.mode === "edit" && !state.quadCrop.active) {
        if (!inInput) stepSelectedImage(1, state.viewMode === "single");
      }
    });
  }

  window.__setQuitSavingBusy = (busy) => {
    setBusy(!!busy, "Đang lưu các thay đổi trước khi thoát…");
  };

  function startLifecycleHeartbeat() {
    const ping = () => fetch("/api/heartbeat", { method: "POST", body: "{}" }).catch(() => {});
    ping();
    setInterval(ping, 2500);

    // Trình duyệt dự phòng (khi không chạy trong host macOS native): cảnh báo khi có ảnh chưa lưu
    if (!window.__SMARTDOC_NATIVE__) {
      window.addEventListener("beforeunload", (e) => {
        const hasDirty = state.documents.some((d) => d.dirty);
        if (hasDirty) {
          e.preventDefault();
          e.returnValue = "Bạn có thay đổi chưa lưu. Bạn có chắc muốn thoát?";
        }
      });
      window.addEventListener("pagehide", () => {
        navigator.sendBeacon("/api/shutdown", "{}");
      });
    }
  }

  function syncStartupPrefsToNative(inspectorVisibleOnOpen) {
    if (window.webkit?.messageHandlers?.nativeBridge) {
      window.webkit.messageHandlers.nativeBridge.postMessage({
        action: "syncStartupPrefs",
        inspectorVisibleOnOpen: !!inspectorVisibleOnOpen,
      });
    }
  }

  function applyInspectorVisibility(visible) {
    const show = !!visible;
    el.rightInspector.classList.toggle("collapsed", !show);
    el.btnToggleInspector.classList.toggle("active", show);
    if (state.quadCrop.active) setTimeout(drawQuadCanvas, 60);
  }

  async function toggleInspectorVisibleOnOpen() {
    const next = !(state.settings?.inspectorVisibleOnOpen !== false);
    try {
      const data = await api("/api/settings", { inspectorVisibleOnOpen: next });
      applyServerState(data, true);
      applyInspectorVisibility(next);
      syncStartupPrefsToNative(next);
    } catch (err) {
      showToast(err.message || "Không lưu được cài đặt thanh công cụ.");
    }
  }

  window.__toggleInspectorOnOpen = toggleInspectorVisibleOnOpen;

  async function init() {
    setupQuadCanvasEvents();
    setupDragAndDrop();
    setupStagePanZoom();
    bindEvents();
    startLifecycleHeartbeat();
    try {
      const data = await api("/api/state");
      if (data.documents && data.documents.length && state.checkedIds.size === 0) {
        const selIdx = Math.max(0, data.selectedIndex);
        state.checkedIds = new Set([(data.documents[selIdx] || data.documents[0]).id]);
        state.lastCheckedIdx = selIdx;
      }
      applyServerState(data, false);
      const showInspector = data.settings?.inspectorVisibleOnOpen !== false;
      applyInspectorVisibility(showInspector);
      syncStartupPrefsToNative(showInspector);
      await initFolderTree(!(data.documents && data.documents.length));
    } catch (_) {}
  }

  init();
})();
