/* ==========================================================================
   PicCrop — Giao diện macOS 27 Native, Menu chuột phải, Lưới thu phóng & Ghép ảnh
   ========================================================================== */

(() => {
  const state = {
    platform: "",
    version: "1.0",
    author: "Lưu Thành Trung",
    email: "trunglt@co-opbank.vn",
    currentFolder: null,
    dropover: { items: [], selectedPaths: new Set(), lastSelectedIdx: -1, expanded: false, pinned: false },
    folderSidebarCollapsed: false,
    fileClipboard: { mode: null, kind: null, paths: [], names: [] }, // mode: "copy" | "cut" | null
    fsHistory: { canUndo: false, canRedo: false, undoLabel: "", redoLabel: "", undoSeq: 0, redoSeq: 0, imgUndoSeq: 0, imgRedoSeq: 0 },
    fsSearch: { query: "", loading: false, folders: [], files: [], reqSeq: 0 },
    documents: [],
    selectedIndex: -1,
    settings: {
      autoCropOnOpen: false,
      cropTolerance: 24,
      saveQuality: 100,
      defaultFolder: null,
      defaultFolderLabel: "",
      inspectorVisibleOnOpen: true,
      folderSidebarWidth: 232,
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
    btnShowFolderSidebar: $("btnShowFolderSidebar"),
    btnSingleShowSidebar: $("btnSingleShowSidebar"),
    btnToggleInspector: $("btnToggleInspector"),
    sidebarTopBar: $("sidebarTopBar"),
    topbarGridBar: $("topbarGridBar"),
    folderSidebar: $("folderSidebar"),
    folderSidebarResizer: $("folderSidebarResizer"),
    folderTreeBody: $("folderTreeBody"),
    btnRefreshFolder: $("btnRefreshFolder"),
    topbarFolderName: $("topbarFolderName"),
    topbarFolderSub: $("topbarFolderSub"),
    dropoverShelf: $("dropoverShelf"),
    dropoverPill: $("dropoverPill"),
    dropoverBadge: $("dropoverBadge"),
    dropoverPanel: $("dropoverPanel"),
    dropoverMeta: $("dropoverMeta"),
    btnDropoverSelectAll: $("btnDropoverSelectAll"),
    btnDropoverPin: $("btnDropoverPin"),
    btnDropoverClear: $("btnDropoverClear"),
    dropoverItems: $("dropoverItems"),
    dropoverActions: $("dropoverActions"),
    btnDropoverMoveHere: $("btnDropoverMoveHere"),
    btnDropoverCopyHere: $("btnDropoverCopyHere"),
    btnDropoverShare: $("btnDropoverShare"),
    gridZoomPill: $("gridZoomPill"),
    btnGridZoomOut: $("btnGridZoomOut"),
    btnGridZoomIn: $("btnGridZoomIn"),
    trashActionsPill: $("trashActionsPill"),
    btnTrashRestore: $("btnTrashRestore"),
    btnTrashPurge: $("btnTrashPurge"),
    topbarSearchWrap: $("topbarSearchWrap"),
    fsSearchInput: $("fsSearchInput"),
    btnClearFsSearch: $("btnClearFsSearch"),
    fsSearchPopover: $("fsSearchPopover"),
    btnSetDefaultFolder: $("btnSetDefaultFolder"),
    btnPermissions: $("btnPermissions"),
    permissionsModalBackdrop: $("permissionsModalBackdrop"),
    btnClosePermissions: $("btnClosePermissions"),
    btnDonePermissions: $("btnDonePermissions"),
    btnPermRefresh: $("btnPermRefresh"),
    btnPermOpenFilesSettings: $("btnPermOpenFilesSettings"),
    btnPermOpenFullDisk: $("btnPermOpenFullDisk"),
    btnPermGrantPick: $("btnPermGrantPick"),
    permGuideBox: $("permGuideBox"),
    permissionsList: $("permissionsList"),
    folderEmptyNotice: $("folderEmptyNotice"),
    btnTheme: $("btnTheme"),
    btnEmptyOpen: $("btnEmptyOpen"),
    btnUndo: $("btnUndo"),
    btnRedo: $("btnRedo"),
    btnShareTopbar: $("btnShareTopbar"),
    btnExitPdfMode: $("btnExitPdfMode"),
    emptyState: $("emptyState"),
    gridWrap: $("gridWrap"),
    gridMarquee: $("gridMarquee"),
    photoGrid: $("photoGrid"),
    viewerWrap: $("viewerWrap"),
    singleTopOverlay: $("singleTopOverlay"),
    btnSingleBack: $("btnSingleBack"),
    singleFolderTitle: $("singleFolderTitle"),
    singleSubMeta: $("singleSubMeta"),
    btnSingleZoomOut: $("btnSingleZoomOut"),
    rngSingleZoom: $("rngSingleZoom"),
    btnSingleZoomIn: $("btnSingleZoomIn"),
    btnSingleInfo: $("btnSingleInfo"),
    btnSingleShare: $("btnSingleShare"),
    btnSingleAutoCrop: $("btnSingleAutoCrop"),
    btnSingleRotate: $("btnSingleRotate"),
    btnSingleAutoTune: $("btnSingleAutoTune"),
    btnSingleEditToggle: $("btnSingleEditToggle"),
    singleInfoPopover: $("singleInfoPopover"),
    btnSingleQuadCrop: $("btnSingleQuadCrop"),
    btnSinglePrev: $("btnSinglePrev"),
    btnSingleNext: $("btnSingleNext"),
    compareBadge: $("compareBadge"),
    pdfTopPager: $("pdfTopPager"),
    btnPdfPrevPage: $("btnPdfPrevPage"),
    pdfPageLabel: $("pdfPageLabel"),
    btnPdfNextPage: $("btnPdfNextPage"),
    stageImage: $("stageImage"),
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
    newFolderModalBackdrop: $("newFolderModalBackdrop"),
    newFolderSub: $("newFolderSub"),
    inpNewFolder: $("inpNewFolder"),
    btnCloseNewFolder: $("btnCloseNewFolder"),
    btnCancelNewFolder: $("btnCancelNewFolder"),
    btnConfirmNewFolder: $("btnConfirmNewFolder"),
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
    winShareModalBackdrop: $("winShareModalBackdrop"),
    winShareSub: $("winShareSub"),
    btnCloseWinShare: $("btnCloseWinShare"),
    btnCancelWinShare: $("btnCancelWinShare"),
    btnWinShareCopy: $("btnWinShareCopy"),
    btnWinShareReveal: $("btnWinShareReveal"),
    btnWinShareOpenWith: $("btnWinShareOpenWith"),
    conflictModalBackdrop: $("conflictModalBackdrop"),
    conflictModalTitle: $("conflictModalTitle"),
    conflictModalSub: $("conflictModalSub"),
    conflictOverwriteSub: $("conflictOverwriteSub"),
    btnCloseConflict: $("btnCloseConflict"),
    btnCancelConflict: $("btnCancelConflict"),
    btnConflictKeepBoth: $("btnConflictKeepBoth"),
    btnConflictMerge: $("btnConflictMerge"),
    btnConflictOverwrite: $("btnConflictOverwrite"),
    btnConflictSkip: $("btnConflictSkip"),
    aboutModalBackdrop: $("aboutModalBackdrop"),
    aboutTitle: $("aboutTitle"),
    aboutVersion: $("aboutVersion"),
    aboutAuthor: $("aboutAuthor"),
    aboutEmail: $("aboutEmail"),
    btnCloseAbout: $("btnCloseAbout"),
    btnOkAbout: $("btnOkAbout"),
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
    const multiTarget =
      state.viewMode === "grid" && state.checkedIds.size > 1 && state.checkedIds.has(doc.id);

    if (isTrashViewActive() || doc.source === "trash") {
      const targetDocs = multiTarget
        ? state.documents.filter((d) => state.checkedIds.has(d.id))
        : [doc];
      const origDirName =
        !multiTarget && doc.externalId
          ? (doc.externalId.replace(/[\\/][^\\/]+$/, "").split(/[\\/]/).filter(Boolean).pop() || "")
          : "";
      const restoreLabel = origDirName
        ? `Khôi phục về "${origDirName}"`
        : "Khôi phục về vị trí cũ";
      const trashItems = [
        {
          label: restoreLabel,
          action: () => restoreTrashDocs(targetDocs, { chooseDest: false }),
        },
        {
          label: "Khôi phục vào thư mục khác…",
          action: () => restoreTrashDocs(targetDocs, { chooseDest: true }),
        },
        { sep: true },
        {
          label: "Copy",
          shortcut: state.platform === "darwin" ? "⌘C" : "Ctrl+C",
          action: () => copyOrCutSelectedImages("copy"),
        },
        { sep: true },
        {
          label: "Xóa vĩnh viễn…",
          shortcut: "Del",
          danger: true,
          action: () => purgeTrashDocs(targetDocs, { emptyAll: false }),
        },
      ];
      showPopupContextMenu(clientX, clientY, trashItems);
      return;
    }

    const items = [
      {
        label: "Crop ảnh tự động",
        shortcut: state.platform === "darwin" ? "⌘T" : "Ctrl+T",
        action: () => runEdit("auto_crop_smart", { fromOriginal: true }, "Đang Crop ảnh tự động…"),
      },
      {
        label: "Chỉnh 4 góc (Kính lúp)",
        shortcut: "C",
        action: () => enterQuadCropMode(),
      },
      { sep: true },
      {
        label: "Xoay phải 90°",
        shortcut: "R",
        action: () => runEdit("rotate_cw"),
      },
      {
        label: "Lật ngang",
        shortcut: "H",
        action: () => runEdit("flip_h"),
      },
      {
        label: "Lật dọc",
        shortcut: "V",
        action: () => runEdit("flip_v"),
      },
      {
        label: "Khôi phục ảnh gốc",
        action: () => runEdit("reset"),
      },
      { sep: true },
      ...(doc.filePath
        ? [
            {
              label: "Đưa vào kệ Dropover",
              action: () => {
                const targets = multiTarget
                  ? state.documents.filter((d) => state.checkedIds.has(d.id) && d.filePath)
                  : [doc];
                addItemsToDropover(
                  targets.map((d) => ({
                    path: d.filePath,
                    name: d.name,
                    isDir: false,
                    isImage: true,
                    ext: (d.name.split(".").pop() || "").toUpperCase(),
                    fileSize: d.fileSize,
                  }))
                );
              },
            },
            {
              label: "Chia sẻ ảnh…",
              action: () => {
                const targetDocs = multiTarget
                  ? state.documents.filter((d) => state.checkedIds.has(d.id))
                  : [doc];
                shareSelectedImages(null, targetDocs, { x: clientX, y: clientY });
              },
            },
            {
              label: "Print",
              shortcut: state.platform === "darwin" ? "⌘P" : "Ctrl+P",
              action: () => {
                const targetDocs = multiTarget
                  ? state.documents.filter((d) => state.checkedIds.has(d.id))
                  : [doc];
                state.checkedIds = new Set(targetDocs.map((d) => d.id));
                state.pdfEmptyExplicit = false;
                switchMode("pdf");
              },
            },
            { sep: true },
            {
              label: "Copy",
              shortcut: state.platform === "darwin" ? "⌘C" : "Ctrl+C",
              action: () => copyOrCutSelectedImages("copy"),
            },
            {
              label: "Cut",
              shortcut: state.platform === "darwin" ? "⌘X" : "Ctrl+X",
              action: () => copyOrCutSelectedImages("cut"),
            },
          ]
        : [
            {
              label: "Chia sẻ ảnh…",
              action: () => {
                const targetDocs = multiTarget
                  ? state.documents.filter((d) => state.checkedIds.has(d.id))
                  : [doc];
                shareSelectedImages(null, targetDocs, { x: clientX, y: clientY });
              },
            },
            {
              label: "Print",
              shortcut: state.platform === "darwin" ? "⌘P" : "Ctrl+P",
              action: () => {
                const targetDocs = multiTarget
                  ? state.documents.filter((d) => state.checkedIds.has(d.id))
                  : [doc];
                state.checkedIds = new Set(targetDocs.map((d) => d.id));
                state.pdfEmptyExplicit = false;
                switchMode("pdf");
              },
            },
          ]),
      ...(canPasteIntoCurrentFolder()
        ? [
            {
              label: "Paste",
              shortcut: state.platform === "darwin" ? "⌘V" : "Ctrl+V",
              action: () => pasteImagesToFolder(),
            },
          ]
        : []),
      {
        label: "Đổi tên file ảnh…",
        shortcut: "F2",
        action: () => openRenameModal(doc),
      },
      { sep: true },
      {
        label: "Xóa",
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
      folderSidebarWidth: 232,
    });
    applyFolderSidebarWidth(232);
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
    if ("currentFolder" in data) {
      state.currentFolder = data.currentFolder || null;
    }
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
    if (data.fsHistory) {
      state.fsHistory = data.fsHistory;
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
    if (state.mode === "pdf") {
      el.stageImage.style.transform = `translate3d(${state.panX}px, ${state.panY}px, 0) scale(${state.zoom})`;
      el.stageImage.style.filter = "none";
      return;
    }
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

  let prePdfInspectorVisible = null;

  function switchMode(nextMode) {
    if (nextMode === state.mode) return;
    hideContextMenu();
    if (state.quadCrop.active) exitQuadCropMode();
    if (state.mode === "pdf") {
      // Giải phóng ngay chuỗi ảnh xem trước & cache khỏi RAM khi rời chế độ Ghép ảnh
      state.pdf.previewDataUrl = null;
      clearPdfPreviewCache();
      el.stageImage.classList.remove("pdf-loading");
      el.stageImage.removeAttribute("src");
    }
    const prevMode = state.mode;
    state.mode = nextMode;
    state.compareOriginal = false;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    state.pdf.pageIndex = 0;

    // Luôn hiển thị thanh công cụ bên phải khi ở chế độ Ghép ảnh; khôi phục trạng thái cũ khi quay lại Chỉnh sửa ảnh
    if (nextMode === "pdf") {
      if (prePdfInspectorVisible === null) {
        prePdfInspectorVisible = !el.rightInspector.classList.contains("collapsed");
      }
      applyInspectorVisibility(true);
    } else if (prevMode === "pdf" && prePdfInspectorVisible !== null) {
      const restoreVis = prePdfInspectorVisible;
      prePdfInspectorVisible = null;
      applyInspectorVisibility(restoreVis);
    }

    renderAll();
    if (nextMode === "pdf") {
      refreshPdfPreview();
    }
  }

  function getUndoRedoPlan() {
    const doc = currentDoc();
    const gridCheckedDocs =
      state.viewMode === "grid" && state.checkedIds.size > 0
        ? state.documents.filter((d) => state.checkedIds.has(d.id))
        : doc
          ? [doc]
          : [];
    const canImgUndo = gridCheckedDocs.some((d) => d.canUndo);
    const canImgRedo = gridCheckedDocs.some((d) => d.canRedo);
    const fh = state.fsHistory || {};
    const canFsUndo = !!fh.canUndo;
    const canFsRedo = !!fh.canRedo;
    const undoKind = !canImgUndo && !canFsUndo
      ? null
      : canFsUndo && (!canImgUndo || (fh.undoSeq || 0) >= (fh.imgUndoSeq || 0))
        ? "fs"
        : "img";
    const redoKind = !canImgRedo && !canFsRedo
      ? null
      : canFsRedo && (!canImgRedo || (fh.redoSeq || 0) >= (fh.imgRedoSeq || 0))
        ? "fs"
        : "img";
    return { undoKind, redoKind, undoLabel: fh.undoLabel || "", redoLabel: fh.redoLabel || "" };
  }

  async function runFsUndoRedo(isUndo) {
    try {
      const data = await api(
        isUndo ? "/api/fs/undo" : "/api/fs/redo",
        {},
        isUndo ? "Đang hoàn tác thao tác file…" : "Đang làm lại thao tác file…"
      );
      if (data.favorites) ftState.favorites = data.favorites;
      if (data.folderColors) {
        const nextMap = {};
        Object.entries(data.folderColors).forEach(([k, v]) => {
          nextMap[normFolderPathKey(k)] = v;
        });
        ftState.folderColors = nextMap;
      }
      ftState.childrenCache.clear();
      applyServerState(data, true);
      renderFolderTree();
      renderFolderBreadcrumb();
    } catch (err) {
      showToast(err.message || (isUndo ? "Không thể hoàn tác thao tác file." : "Không thể làm lại thao tác file."));
    }
  }

  async function handleUndoAction() {
    const plan = getUndoRedoPlan();
    if (!plan.undoKind) return;
    if (plan.undoKind === "fs") {
      await runFsUndoRedo(true);
    } else {
      await runEdit("undo");
    }
  }

  async function handleRedoAction() {
    const plan = getUndoRedoPlan();
    if (!plan.redoKind) return;
    if (plan.redoKind === "fs") {
      await runFsUndoRedo(false);
    } else {
      await runEdit("redo");
    }
  }

  function renderAll() {
    const doc = currentDoc();
    const hasDoc = !!doc;
    const hasAny = state.documents.length > 0;
    const pdfTargets = getPdfTargetDocs();

    const urPlan = getUndoRedoPlan();
    el.btnUndo.disabled = !urPlan.undoKind;
    el.btnRedo.disabled = !urPlan.redoKind;
    el.btnUndo.title =
      urPlan.undoKind === "fs" && urPlan.undoLabel
        ? `Hoàn tác: ${urPlan.undoLabel} (⌘Z / Ctrl+Z)`
        : "Hoàn tác (⌘Z / Ctrl+Z)";
    el.btnRedo.title =
      urPlan.redoKind === "fs" && urPlan.redoLabel
        ? `Làm lại: ${urPlan.redoLabel} (⇧⌘Z / Ctrl+Y)`
        : "Làm lại (⇧⌘Z / Ctrl+Y)";
    if (el.btnShareTopbar) {
      el.btnShareTopbar.disabled = getSaveTargetDocs().length === 0;
    }
    el.btnExportPdf.disabled = pdfTargets.length === 0;

    const gridSelCount = state.checkedIds.size;
    const hasEditTarget = state.viewMode === "single" ? hasDoc : gridSelCount > 0;
    const editBtns = [
      el.btnAutoCropSmart,
      el.btnRotCW,
      el.btnFlipH,
      el.btnFlipV,
      el.btnDeskew,
      el.rngAngle,
      el.btnApplyAngle,
      el.btnAutoTune,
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

    if (el.btnExitPdfMode) {
      el.btnExitPdfMode.classList.toggle("hidden", state.mode !== "pdf");
    }
    el.editInspectorBody.classList.toggle("hidden", state.mode !== "edit");
    el.pdfInspectorBody.classList.toggle("hidden", state.mode !== "pdf");

    el.multiSelectBanner.classList.toggle("hidden", gridSelCount <= 1);
    el.multiSelectText.textContent = `Đang chọn ${gridSelCount} ảnh — công cụ bên dưới áp dụng cho cả ${gridSelCount} ảnh`;

    renderPhotoGrid();
    renderStage();
    renderBottomDock();
    renderStatusBar();
    renderDropoverShelf();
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
    if (isTrashViewActive() || targets.every((d) => d.source === "trash")) {
      await purgeTrashDocs(targets, { emptyAll: false });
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
    const cutSet =
      state.fileClipboard.mode === "cut" ? new Set(state.fileClipboard.paths) : null;
    const qRaw = (state.fsSearch.query || "").trim();

    // Tái sử dụng DOM khi danh sách & phiên bản ảnh không đổi -> không nạp/giải mã lại ảnh khi chỉ đổi chọn
    const fp = state.documents
      .map((d) => `${d.id}:${d.version}:${d.name}:${d.dirty ? 1 : 0}:${d.width}x${d.height}`)
      .join("|");
    if (fp === lastGridFingerprint && el.photoGrid.children.length === state.documents.length) {
      const cards = el.photoGrid.children;
      for (let i = 0; i < cards.length; i++) {
        const doc = state.documents[i];
        const docId = cards[i].dataset.docId;
        cards[i].classList.toggle("selected", !!docId && state.checkedIds.has(docId));
        cards[i].classList.toggle("is-cut", !!(cutSet && doc && doc.filePath && cutSet.has(doc.filePath)));
        const hiddenBySearch = !!(qRaw && doc && !matchesSearchQuery(doc.name || "", qRaw));
        cards[i].classList.toggle("search-hidden", hiddenBySearch);
      }
      return;
    }
    lastGridFingerprint = fp;
    el.photoGrid.innerHTML = "";
    const frag = document.createDocumentFragment();

    state.documents.forEach((doc, idx) => {
      const isSelected = state.checkedIds.has(doc.id);
      const isCut = !!(cutSet && doc.filePath && cutSet.has(doc.filePath));
      const hiddenBySearch = !!(qRaw && !matchesSearchQuery(doc.name || "", qRaw));
      const card = document.createElement("div");
      card.className =
        "photo-card" +
        (isSelected ? " selected" : "") +
        (isCut ? " is-cut" : "") +
        (hiddenBySearch ? " search-hidden" : "");
      card.dataset.docId = doc.id;
      card.dataset.idx = String(idx);
      card.draggable = true;
      card.title = `${doc.name}${doc.width && doc.height ? ` (${doc.width}×${doc.height})` : ""}`;
      const rawAr = doc.width > 0 && doc.height > 0 ? doc.width / doc.height : 1.3333;
      const clampedAr = Math.max(0.25, Math.min(4.0, rawAr));
      card.classList.add(clampedAr < 0.99 ? "is-portrait" : "is-landscape");
      card.style.setProperty("--ar", clampedAr.toFixed(4));
      card.innerHTML = `
        <div class="photo-thumb-box">
          <img class="photo-thumb-img" src="/api/image/${doc.id}/current?v=${doc.version}&max=480" alt="" draggable="false" loading="lazy" decoding="async" />
          ${doc.dirty ? '<span class="photo-dirty-dot" title="Đã chỉnh sửa chưa lưu"></span>' : ""}
        </div>
      `;
      const thumbImg = card.querySelector(".photo-thumb-img");
      if (thumbImg) {
        thumbImg.addEventListener(
          "load",
          () => {
            if (thumbImg.naturalWidth > 0 && thumbImg.naturalHeight > 0) {
              const natAr = Math.max(0.25, Math.min(4.0, thumbImg.naturalWidth / thumbImg.naturalHeight));
              if (Math.abs(natAr - clampedAr) > 0.02 || !doc.width || !doc.height) {
                card.style.setProperty("--ar", natAr.toFixed(4));
                card.classList.toggle("is-portrait", natAr < 0.99);
                card.classList.toggle("is-landscape", natAr >= 0.99);
              }
            }
          },
          { once: true }
        );
      }

      // Bấm vào cả hình để chọn tức thời kiểu Apple Photos (⌘/Ctrl+Bấm chọn thêm, Shift+Bấm chọn dải)
      card.addEventListener("click", (e) => {
        e.stopPropagation();
        activeNavPane = "grid";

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

        // Phản hồi UI tức thời 0ms, đồng bộ selectedIndex nền lên backend
        if (idx !== state.selectedIndex) {
          state.selectedIndex = idx;
          renderAll();
          fetch("/api/select", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ index: idx }),
          }).catch(() => {});
        } else {
          renderAll();
        }
      });

      card.addEventListener("dblclick", (e) => {
        e.stopPropagation();
        activeNavPane = "grid";
        state.checkedIds = new Set([doc.id]);
        state.lastCheckedIdx = idx;
        if (idx !== state.selectedIndex) {
          state.selectedIndex = idx;
          fetch("/api/select", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ index: idx }),
          }).catch(() => {});
        }
        enterSingleView(card);
      });

      // Nhấp chuột phải lên ảnh mở menu ngữ cảnh (phản hồi tức thời 0ms)
      card.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!state.checkedIds.has(doc.id)) {
          state.checkedIds = new Set([doc.id]);
          state.lastCheckedIdx = idx;
        }
        if (idx !== state.selectedIndex) {
          state.selectedIndex = idx;
          fetch("/api/select", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ index: idx }),
          }).catch(() => {});
        }
        renderAll();
        openImageContextMenu(e.clientX, e.clientY, state.documents[idx] || doc, idx);
      });

      card.addEventListener("dragstart", (e) => {
        dragFromIdx = idx;
        const dragDocs =
          state.checkedIds.has(doc.id) && state.checkedIds.size > 1
            ? state.documents.filter((d) => state.checkedIds.has(d.id) && d.filePath)
            : doc.filePath
              ? [doc]
              : [];
        if (dragDocs.length) {
          beginInternalDrag(
            dragDocs.map((d) => ({
              path: d.filePath,
              name: d.name,
              isDir: false,
              isImage: true,
              ext: (d.name.split(".").pop() || "").toUpperCase(),
              fileSize: d.fileSize,
            })),
            "grid"
          );
        }
        e.dataTransfer.effectAllowed = "copyMove";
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
        endInternalDrag();
        const data = await api("/api/reorder", { fromIndex: from, toIndex: idx });
        applyServerState(data, false);
      });
      card.addEventListener("dragend", () => {
        dragFromIdx = -1;
        endInternalDrag();
        card.classList.remove("drag-over");
      });

      frag.appendChild(card);
    });
    el.photoGrid.appendChild(frag);
  }

  let preSingleInspectorVisible = null;

  async function enterSingleView(sourceCard = null) {
    const doc = currentDoc();
    if (!doc) return;
    hideContextMenu();
    hideSingleInfoPopover();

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
      // Lưu trạng thái bảng công cụ ở lưới để khôi phục khi quay về, đồng thời luôn mở thanh công cụ bên phải khi xem hình đơn (vẫn có thể tắt thủ công)
      if (preSingleInspectorVisible === null) {
        preSingleInspectorVisible = !el.rightInspector.classList.contains("collapsed");
      }
      applyInspectorVisibility(true);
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
  }

  function exitSingleView() {
    if (state.viewMode !== "single") return;
    hideContextMenu();
    hideSingleInfoPopover();
    const activeDoc = currentDoc();
    state.viewMode = "grid";
    state.compareOriginal = false;
    state.zoom = 1;
    state.panX = 0;
    state.panY = 0;
    el.viewerWrap.classList.remove("viewer-fade-in");
    if (preSingleInspectorVisible !== null) {
      applyInspectorVisibility(preSingleInspectorVisible);
      preSingleInspectorVisible = null;
    }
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
    state.gridTileSize = Math.max(105, Math.min(360, Math.round(px)));
    el.photoGrid.style.setProperty("--grid-tile", `${state.gridTileSize}px`);
    if (el.btnGridZoomOut) el.btnGridZoomOut.disabled = state.gridTileSize <= 105;
    if (el.btnGridZoomIn) el.btnGridZoomIn.disabled = state.gridTileSize >= 360;
    try {
      localStorage.setItem("piccrop_grid_tile", String(state.gridTileSize));
    } catch {}
  }

  function formatPhotoTimestamp(tsSeconds) {
    if (!tsSeconds || !Number.isFinite(tsSeconds)) return "";
    const d = new Date(tsSeconds * 1000);
    if (Number.isNaN(d.getTime())) return "";
    const pad2 = (n) => String(n).padStart(2, "0");
    return `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}/${d.getFullYear()} lúc ${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
  }

  function hideSingleInfoPopover() {
    if (el.singleInfoPopover) el.singleInfoPopover.classList.add("hidden");
    if (el.btnSingleInfo) el.btnSingleInfo.classList.remove("active");
  }

  function renderSingleInfoPopover() {
    if (!el.singleInfoPopover || el.singleInfoPopover.classList.contains("hidden")) return;
    const doc = currentDoc();
    if (!doc) {
      hideSingleInfoPopover();
      return;
    }
    const rows = [
      ["Tên file", doc.name || "—"],
      ["Kích cỡ ảnh", doc.width && doc.height ? `${doc.width} × ${doc.height} px` : "—"],
      ["Dung lượng", formatFileSize(doc.fileSize) || "—"],
      ["Thời gian", formatPhotoTimestamp(doc.modifiedAt) || "—"],
      ["Trạng thái", doc.dirty ? "Đã chỉnh sửa chưa lưu" : "Ảnh gốc"],
    ];
    el.singleInfoPopover.innerHTML = rows
      .map(
        ([k, v]) =>
          `<div class="single-info-row"><span class="single-info-key">${escapeHtml(k)}</span><span class="single-info-val">${escapeHtml(v)}</span></div>`
      )
      .join("");
  }

  function syncSingleEditButton() {
    if (!el.btnSingleEditToggle) return;
    const inspectorOpen = !el.rightInspector.classList.contains("collapsed");
    el.btnSingleEditToggle.textContent = inspectorOpen ? "Xong" : "Sửa";
    el.btnSingleEditToggle.classList.toggle("active", inspectorOpen);
  }

  function renderSinglePhotoChrome() {
    const isSingle = state.mode === "edit" && state.viewMode === "single" && !state.quadCrop.active && state.documents.length > 0;
    const total = state.documents.length;
    const idx = state.selectedIndex;
    const doc = currentDoc();

    el.viewerWrap.classList.toggle("apple-photos-single", isSingle);
    if (el.topbarGridBar) el.topbarGridBar.classList.toggle("hidden", isSingle);
    el.singleTopOverlay.classList.toggle("hidden", !isSingle);
    el.btnSinglePrev.classList.toggle("hidden", !isSingle || idx <= 0);
    el.btnSingleNext.classList.toggle("hidden", !isSingle || idx >= total - 1);
    if (el.btnSingleQuadCrop) el.btnSingleQuadCrop.classList.toggle("hidden", !isSingle);

    if (!isSingle) {
      hideSingleInfoPopover();
      return;
    }

    if (el.singleFolderTitle) {
      const folderName = state.currentFolder
        ? state.currentFolder.split(/[\\/]/).filter(Boolean).pop() || state.currentFolder
        : "";
      el.singleFolderTitle.textContent = folderName || (doc ? doc.name : "");
      el.singleFolderTitle.title = doc ? doc.name : "";
    }
    if (el.singleSubMeta) {
      const tsLabel = doc ? formatPhotoTimestamp(doc.modifiedAt) : "";
      const counterStr = `${idx + 1} / ${total}`;
      el.singleSubMeta.textContent = tsLabel ? `${tsLabel}  •  ${counterStr}` : counterStr;
    }
    if (el.btnSingleAutoTune) {
      el.btnSingleAutoTune.classList.toggle("active", !!(doc && doc.autoTuned));
    }
    syncSingleEditButton();
    syncSingleZoomUI();
    renderSingleInfoPopover();
  }

  function syncSingleZoomUI() {
    const pct = Math.round(state.zoom * 100);
    if (el.rngSingleZoom) {
      el.rngSingleZoom.value = String(Math.max(50, Math.min(400, pct)));
      el.rngSingleZoom.title = `${pct}% (nhấp đúp để đặt lại 100%)`;
    }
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
      el.bottomDock.classList.add("hidden");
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
      prefetchAdjacentImages(state.selectedIndex);
    }
  }

  // Nạp trước nhẹ ảnh kế tiếp & ảnh trước đó để chuyển ảnh 0ms không chớp trắng
  const prefetchedUrls = new Set();
  function prefetchAdjacentImages(centerIdx) {
    if (state.mode !== "edit" || state.viewMode !== "single" || !state.documents.length) return;
    for (const delta of [1, -1]) {
      const target = state.documents[centerIdx + delta];
      if (!target) continue;
      const url = `/api/image/${target.id}/current?v=${target.version}&max=1600`;
      if (prefetchedUrls.has(url)) continue;
      prefetchedUrls.add(url);
      if (prefetchedUrls.size > 40) {
        const first = prefetchedUrls.values().next().value;
        if (first) prefetchedUrls.delete(first);
      }
      const img = new Image();
      img.decoding = "async";
      img.src = url;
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

    // Chế độ Lưới ảnh & xem đơn: không hiện thanh trượt nổi phía dưới
    el.bottomDock.innerHTML = "";
  }

  function playStageSwipeEffect(className) {
    const img = el.stageImage;
    if (!img) return;
    img.classList.remove(
      "swipe-in-next",
      "swipe-in-prev",
      "swipe-bounce-left",
      "swipe-bounce-right",
      "pdf-page-in-down",
      "pdf-page-in-up",
      "pdf-bounce-up",
      "pdf-bounce-down"
    );
    // Force reflow để animation chạy lại mượt mà khi vuốt / cuộn liên tiếp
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
    const doc = currentDoc();
    if (!doc) return;
    hideContextMenu();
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
  // Các thao tác Chỉnh sửa, Lưu & Ghép ảnh / Print
  // ------------------------------------------------------------------

  async function runEdit(op, extra = {}, busyText = "") {
    if (state.quadCrop.active) exitQuadCropMode();
    state.compareOriginal = false;
    const targetIds = state.viewMode === "grid" && state.checkedIds.size > 0 ? [...state.checkedIds] : [];
    const data = await api("/api/edit", { op, targetIds, ...extra }, busyText);
    applyServerState(data, true);
  }

  async function handleSaveOverwrite() {
    const targets = getSaveTargetDocs();
    if (!targets.length) return;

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
    const label =
      targets.length > 1 ? `Đang lưu ${targets.length} ảnh vào thư mục mới…` : "Đang lưu file mới…";
    const data = await api("/api/save-as", { targetIds: targets.map((d) => d.id) }, label);
    applyServerState(data, true);
  }

  // Bộ nhớ đệm xem trước từng trang PDF phía client + nạp trước trang kề (cuộn trang 0ms mượt mà)
  const pdfPreviewCache = new Map();
  const pdfPreviewInFlight = new Map();
  let pdfPreviewRequestSeq = 0;

  function clearPdfPreviewCache() {
    pdfPreviewCache.clear();
    pdfPreviewInFlight.clear();
    pdfPreviewRequestSeq++;
  }

  function getPdfLayoutSignature(targets) {
    const docSig = targets.map((d) => `${d.id}:${d.version}`).join(",");
    return [
      state.pdf.imagesPerPage,
      state.pdf.pageSize,
      state.pdf.orientation,
      state.pdf.marginMm,
      state.pdf.spacingMm,
      state.pdf.fitMode,
      state.pdf.autoRotateCell ? 1 : 0,
      state.pdf.drawBorder ? 1 : 0,
      state.pdf.showPageNumbers ? 1 : 0,
      docSig,
    ].join("|");
  }

  function preDecodeImageUrl(dataUrl) {
    if (!dataUrl) return Promise.resolve();
    const img = new Image();
    img.decoding = "async";
    img.src = dataUrl;
    if (typeof img.decode === "function") {
      return img.decode().catch(() => {});
    }
    return new Promise((resolve) => {
      img.onload = resolve;
      img.onerror = resolve;
    });
  }

  function fetchPdfPreviewPageCached(targets, pageIdx) {
    const layoutSig = getPdfLayoutSignature(targets);
    const cacheKey = `${layoutSig}#${pageIdx}`;
    const hit = pdfPreviewCache.get(cacheKey);
    if (hit) {
      // Đưa lên cuối Map để duy trì LRU
      pdfPreviewCache.delete(cacheKey);
      pdfPreviewCache.set(cacheKey, hit);
      return Promise.resolve(hit);
    }
    const pending = pdfPreviewInFlight.get(cacheKey);
    if (pending) return pending;

    const payload = {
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
      pageIndex: pageIdx,
    };

    const task = fetch("/api/pdf/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then(async (resp) => {
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Không tạo được bản xem trước trang");
        await preDecodeImageUrl(res.imageDataUrl);
        const entry = {
          totalPages: res.totalPages,
          pageIndex: res.pageIndex,
          imageDataUrl: res.imageDataUrl,
        };
        pdfPreviewCache.set(cacheKey, entry);
        if (pdfPreviewCache.size > 32) {
          const oldest = pdfPreviewCache.keys().next().value;
          if (oldest) pdfPreviewCache.delete(oldest);
        }
        return entry;
      })
      .finally(() => {
        pdfPreviewInFlight.delete(cacheKey);
      });

    pdfPreviewInFlight.set(cacheKey, task);
    return task;
  }

  function prefetchPdfAdjacentPages(targets, centerIdx, totalPages, reqSeq) {
    if (state.mode !== "pdf" || totalPages <= 1) return;
    const offsets = [1, -1, 2];
    const queue = offsets
      .map((d) => centerIdx + d)
      .filter((p) => p >= 0 && p < totalPages);
    if (!queue.length) return;

    const runNext = (i) => {
      if (i >= queue.length || state.mode !== "pdf" || reqSeq !== pdfPreviewRequestSeq) return;
      const p = queue[i];
      const layoutSig = getPdfLayoutSignature(targets);
      const cacheKey = `${layoutSig}#${p}`;
      if (pdfPreviewCache.has(cacheKey)) {
        runNext(i + 1);
        return;
      }
      fetchPdfPreviewPageCached(targets, p)
        .catch(() => {})
        .finally(() => {
          if (state.mode === "pdf" && reqSeq === pdfPreviewRequestSeq) {
            setTimeout(() => runNext(i + 1), 16);
          }
        });
    };
    setTimeout(() => runNext(0), 25);
  }

  function updatePdfPagerUIInstant(totalPages, curPage) {
    state.pdf.totalPages = totalPages;
    state.pdf.pageIndex = curPage;
    if (el.pdfPageLabel) {
      el.pdfPageLabel.textContent = totalPages > 0 ? `Trang ${curPage + 1} / ${totalPages}` : "0 trang";
    }
    if (el.btnPdfPrevPage) el.btnPdfPrevPage.disabled = totalPages === 0 || curPage <= 0;
    if (el.btnPdfNextPage) el.btnPdfNextPage.disabled = totalPages === 0 || curPage >= totalPages - 1;
  }

  function playPdfPageTransition(animateDir, axis) {
    if (!animateDir || state.mode !== "pdf") return;
    if (axis === "x") {
      playStageSwipeEffect(animateDir > 0 ? "swipe-in-next" : "swipe-in-prev");
    } else {
      playStageSwipeEffect(animateDir > 0 ? "pdf-page-in-down" : "pdf-page-in-up");
    }
  }

  function stepPdfPreviewPage(dir, axis = "y") {
    const targets = getPdfTargetDocs();
    const total = Math.max(1, Math.ceil(targets.length / Math.max(1, state.pdf.imagesPerPage)));
    const nextPage = state.pdf.pageIndex + dir;
    if (nextPage >= 0 && nextPage < total) {
      state.pdf.pageIndex = nextPage;
      refreshPdfPreview(dir, axis);
    } else {
      if (axis === "x") {
        playStageSwipeEffect(dir > 0 ? "swipe-bounce-left" : "swipe-bounce-right");
      } else {
        playStageSwipeEffect(dir > 0 ? "pdf-bounce-up" : "pdf-bounce-down");
      }
    }
  }

  async function refreshPdfPreview(animateDir = 0, axis = "y") {
    const targets = getPdfTargetDocs();
    if (!targets.length) {
      state.pdf.previewDataUrl = null;
      state.pdf.totalPages = 0;
      state.pdf.pageIndex = 0;
      el.stageImage.classList.remove("pdf-loading");
      renderAll();
      return;
    }

    const totalPages = Math.max(1, Math.ceil(targets.length / Math.max(1, state.pdf.imagesPerPage)));
    const targetPage = Math.max(0, Math.min(state.pdf.pageIndex, totalPages - 1));
    updatePdfPagerUIInstant(totalPages, targetPage);

    const reqSeq = ++pdfPreviewRequestSeq;
    const layoutSig = getPdfLayoutSignature(targets);
    const cacheKey = `${layoutSig}#${targetPage}`;
    const cached = pdfPreviewCache.get(cacheKey);

    if (cached) {
      pdfPreviewCache.delete(cacheKey);
      pdfPreviewCache.set(cacheKey, cached);
      state.pdf.totalPages = cached.totalPages;
      state.pdf.pageIndex = cached.pageIndex;
      state.pdf.previewDataUrl = cached.imageDataUrl;
      el.stageImage.classList.remove("pdf-loading");
      if (state.mode === "pdf") {
        if (el.stageImage.getAttribute("src") !== cached.imageDataUrl) {
          el.stageImage.src = cached.imageDataUrl;
        }
        el.stageImage.style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom})`;
        el.stageImage.style.filter = "none";
        if (animateDir !== 0) {
          playPdfPageTransition(animateDir, axis);
        }
        prefetchPdfAdjacentPages(targets, cached.pageIndex, cached.totalPages, reqSeq);
      } else {
        renderAll();
      }
      return;
    }

    let loadingTimer = setTimeout(() => {
      if (reqSeq === pdfPreviewRequestSeq && state.mode === "pdf") {
        el.stageImage.classList.add("pdf-loading");
      }
    }, 90);

    try {
      const res = await fetchPdfPreviewPageCached(targets, targetPage);
      clearTimeout(loadingTimer);
      if (reqSeq !== pdfPreviewRequestSeq || state.mode !== "pdf") return;
      state.pdf.totalPages = res.totalPages;
      state.pdf.pageIndex = res.pageIndex;
      state.pdf.previewDataUrl = res.imageDataUrl;
      el.stageImage.classList.remove("pdf-loading");
      renderAll();
      if (animateDir !== 0) {
        playPdfPageTransition(animateDir, axis);
      }
      prefetchPdfAdjacentPages(targets, res.pageIndex, res.totalPages, reqSeq);
    } catch (err) {
      clearTimeout(loadingTimer);
      if (reqSeq === pdfPreviewRequestSeq) {
        el.stageImage.classList.remove("pdf-loading");
        showToast(err.message || "Không tải được trang xem trước.");
      }
    }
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
      if (dragFromIdx >= 0 || dragFavIdx >= 0 || activeDragItems || !e.dataTransfer?.types?.includes("Files")) return;
      if (e.target && e.target.closest && e.target.closest("#dropoverShelf")) return;
      e.preventDefault();
      dragCounter++;
      el.dropOverlay.classList.remove("hidden");
    });
    window.addEventListener("dragover", (e) => {
      if (dragFromIdx >= 0 || dragFavIdx >= 0 || activeDragItems) return;
      if (e.target && e.target.closest && e.target.closest("#dropoverShelf")) return;
      e.preventDefault();
    });
    window.addEventListener("dragleave", () => {
      if (dragFromIdx >= 0 || dragFavIdx >= 0 || activeDragItems) return;
      dragCounter = Math.max(0, dragCounter - 1);
      if (dragCounter === 0) el.dropOverlay.classList.add("hidden");
    });
    window.addEventListener("drop", async (e) => {
      if (dragFromIdx >= 0 || dragFavIdx >= 0 || activeDragItems) return;
      if (e.target && e.target.closest && e.target.closest("#dropoverShelf")) return;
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

    function resetLiveSwipeDrag() {
      el.stageImage.classList.remove("swiping-live");
      updateLivePreviewTransform();
    }

    el.viewerWrap.addEventListener(
      "wheel",
      (e) => {
        if (!state.documents.length) return;
        e.preventDefault();

        // Nếu đang cuộn trên cột sắp xếp ảnh -> cuộn mượt danh sách thumbnail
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
            if (canSwipePdf) resetLiveSwipeDrag();
          }, 145);

          const now = performance.now();
          if (pdfWheelLocked) {
            if (now - pdfWheelLastTriggerAt > 155 && absY >= 20 && absY >= pdfWheelPrevAbsY) {
              pdfWheelLocked = false;
              pdfWheelAccumY = 0;
            } else {
              pdfWheelPrevAbsY = absY;
              return;
            }
          }

          pdfWheelAccumY += e.deltaY;
          pdfWheelPrevAbsY = absY;

          // Phản hồi kéo dọc trực tiếp mượt mà theo trackpad/chuột ở chế độ Ghép ảnh
          if (canSwipePdf) {
            const totalPdf = Math.max(1, state.pdf.totalPages);
            const atEdge =
              (pdfWheelAccumY > 0 && state.pdf.pageIndex >= totalPdf - 1) ||
              (pdfWheelAccumY < 0 && state.pdf.pageIndex <= 0);
            const maxShift = atEdge ? 14 : 30;
            const visualShift = Math.max(-maxShift, Math.min(maxShift, -pdfWheelAccumY * (atEdge ? 0.3 : 0.6)));
            el.stageImage.classList.add("swiping-live");
            el.stageImage.style.transform = `translate3d(0px, ${visualShift}px, 0px) scale(${state.zoom})`;
          }

          clearTimeout(pdfWheelResetTimer);
          pdfWheelResetTimer = setTimeout(() => {
            pdfWheelAccumY = 0;
            if (canSwipePdf) resetLiveSwipeDrag();
          }, 140);

          if (Math.abs(pdfWheelAccumY) >= 34) {
            const dir = pdfWheelAccumY > 0 ? 1 : -1;
            pdfWheelAccumY = 0;
            pdfWheelLocked = true;
            pdfWheelLastTriggerAt = now;
            el.stageImage.classList.remove("swiping-live");
            if (canSwipeSingle) {
              stepSelectedImage(dir, true);
            } else {
              stepPdfPreviewPage(dir, "y");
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
              stepPdfPreviewPage(dir, "x");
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

    // Menu chuột phải trên khoảng trống của lưới xem ảnh (Tạo thư mục mới, Dán ảnh, Chọn tất cả, Làm mới)
    el.gridWrap.addEventListener("contextmenu", (e) => {
      if (e.target.closest(".photo-card")) return;
      e.preventDefault();
      e.stopPropagation();
      openGridEmptyContextMenu(e.clientX, e.clientY);
    });

    el.gridWrap.addEventListener("mousedown", () => {
      activeNavPane = "grid";
    });

    el.gridWrap.addEventListener(
      "wheel",
      (e) => {
        hideContextMenu();
        if (e.ctrlKey || e.metaKey) {
          e.preventDefault();
          if (state.mode === "edit" && state.viewMode === "grid" && state.documents.length) {
            const delta = e.deltaY < 0 ? 18 : -18;
            setGridTileSize(state.gridTileSize + delta);
          }
        }
      },
      { passive: false }
    );

    // Điều khiển chế độ xem đơn kiểu Apple Photos macOS 27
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
    el.rngSingleZoom.oninput = () => setZoom(parseInt(el.rngSingleZoom.value, 10) / 100);
    el.rngSingleZoom.ondblclick = () => setZoom(1);

    if (el.btnSingleInfo) {
      el.btnSingleInfo.onclick = (e) => {
        e.stopPropagation();
        const willShow = el.singleInfoPopover.classList.contains("hidden");
        el.singleInfoPopover.classList.toggle("hidden", !willShow);
        el.btnSingleInfo.classList.toggle("active", willShow);
        if (willShow) renderSingleInfoPopover();
      };
    }
    if (el.btnSingleShare) {
      el.btnSingleShare.onclick = (e) => {
        e.stopPropagation();
        const cur = currentDoc();
        if (cur) shareSelectedImages(el.btnSingleShare, [cur]);
      };
    }
    if (el.btnSingleAutoCrop) {
      el.btnSingleAutoCrop.onclick = (e) => {
        e.stopPropagation();
        runEdit("auto_crop_smart", { fromOriginal: true }, "Đang Crop ảnh tự động…");
      };
    }
    if (el.btnSingleRotate) {
      el.btnSingleRotate.onclick = (e) => {
        e.stopPropagation();
        runEdit("rotate_cw");
      };
    }
    if (el.btnSingleAutoTune) {
      el.btnSingleAutoTune.onclick = (e) => {
        e.stopPropagation();
        runEdit("auto_tune", {}, "Đang tối ưu ảnh…");
      };
    }
    if (el.btnSingleEditToggle) {
      el.btnSingleEditToggle.onclick = (e) => {
        e.stopPropagation();
        const willOpen = el.rightInspector.classList.contains("collapsed");
        applyInspectorVisibility(willOpen);
        syncSingleEditButton();
      };
    }
    if (el.btnSingleQuadCrop) {
      el.btnSingleQuadCrop.onclick = (e) => {
        e.stopPropagation();
        enterQuadCropMode();
      };
    }
  }

  // ------------------------------------------------------------------
  // Chia sẻ ảnh qua ứng dụng khác (macOS NSSharingServicePicker / Windows)
  // ------------------------------------------------------------------

  let pendingWinSharePaths = [];

  function closeWinShareModal() {
    if (el.winShareModalBackdrop) el.winShareModalBackdrop.classList.add("hidden");
    pendingWinSharePaths = [];
  }

  async function shareSelectedImages(anchorEl = null, explicitDocs = null, point = null) {
    const targets =
      Array.isArray(explicitDocs) && explicitDocs.length
        ? explicitDocs.filter(Boolean)
        : getSaveTargetDocs();
    if (!targets.length) {
      showToast("Chưa chọn ảnh nào để chia sẻ.");
      return;
    }

    // Cảnh báo bắt buộc lưu ảnh trước khi chia sẻ nếu có ảnh đã chỉnh sửa nhưng chưa lưu
    const dirtyTargets = targets.filter((d) => d.dirty);
    if (dirtyTargets.length > 0) {
      const preview = dirtyTargets
        .slice(0, 3)
        .map((d) => `"${d.name || "Ảnh"}"`)
        .join(", ");
      const more = dirtyTargets.length > 3 ? ` và ${dirtyTargets.length - 3} ảnh khác` : "";
      const warnMsg =
        dirtyTargets.length === 1
          ? `Ảnh ${preview} đã chỉnh sửa nhưng chưa được lưu. Bạn cần lưu ảnh trước khi chia sẻ.`
          : `Có ${dirtyTargets.length} ảnh đã chỉnh sửa nhưng chưa được lưu (${preview}${more}). Bạn cần lưu các ảnh này trước khi chia sẻ.`;
      const shouldSave = await showConfirmModal(
        "Cần lưu ảnh trước khi chia sẻ",
        warnMsg,
        dirtyTargets.length > 1 ? `Lưu ${dirtyTargets.length} ảnh & Chia sẻ` : "Lưu & Chia sẻ",
        false
      );
      if (!shouldSave) return;
      try {
        const saveRes = await api(
          "/api/save",
          { targetIds: dirtyTargets.map((d) => d.id) },
          dirtyTargets.length > 1 ? `Đang lưu ${dirtyTargets.length} ảnh…` : "Đang lưu ảnh…"
        );
        applyServerState(saveRes, true);
        if (saveRes && saveRes.cancelled) return;
        const stillDirty = targets.some((t) => {
          const fresh = state.documents.find((d) => d.id === t.id);
          return fresh && fresh.dirty;
        });
        if (stillDirty) {
          showToast("Ảnh chưa được lưu nên đã hủy chia sẻ.");
          return;
        }
      } catch (err) {
        showToast(err.message || "Không thể lưu ảnh trước khi chia sẻ.");
        return;
      }
    }

    try {
      const res = await api(
        "/api/prepare-share-files",
        { targetIds: targets.map((d) => d.id) },
        targets.length > 1 ? `Đang chuẩn bị chia sẻ ${targets.length} ảnh…` : ""
      );
      const paths = res.paths || [];
      if (!paths.length) {
        showToast("Không chuẩn bị được file ảnh để chia sẻ.");
        return;
      }

      if (window.webkit?.messageHandlers?.nativeBridge) {
        let x = window.innerWidth - 110;
        let y = 52;
        if (anchorEl && anchorEl.getBoundingClientRect) {
          const r = anchorEl.getBoundingClientRect();
          x = r.left + r.width / 2;
          y = r.bottom + 4;
        } else if (point && Number.isFinite(point.x) && Number.isFinite(point.y)) {
          x = point.x;
          y = point.y;
        }
        window.webkit.messageHandlers.nativeBridge.postMessage({
          action: "shareFiles",
          paths,
          x,
          y,
        });
        return;
      }

      // Windows / trình duyệt dự phòng: mở hộp thoại Chia sẻ gọn
      pendingWinSharePaths = paths;
      if (el.winShareSub) {
        el.winShareSub.textContent =
          paths.length > 1
            ? `Đã sẵn sàng ${paths.length} ảnh để gửi sang Zalo, Mail, Telegram hoặc ứng dụng khác`
            : `Ảnh "${res.names?.[0] || ""}" đã sẵn sàng để gửi sang ứng dụng khác`;
      }
      if (el.winShareModalBackdrop) el.winShareModalBackdrop.classList.remove("hidden");
    } catch (err) {
      showToast(err.message || "Không thể chia sẻ ảnh.");
    }
  }

  window.__shareSelectedImages = () => shareSelectedImages(el.btnShareTopbar);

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
    el.aboutVersion.textContent = `Phiên bản ${state.version || "1.0"}`;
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
          label: "Print",
          shortcut: "Ctrl+P",
          disabled: !hasDocs,
          action: () => {
            if (state.mode !== "pdf") switchMode("pdf");
            openPrintToModal();
          },
        },
        {
          label: "Chia sẻ ảnh…",
          disabled: !canSave,
          action: () => shareSelectedImages(el.btnShareTopbar),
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
          label: "Quyền truy cập thư mục & ổ đĩa…",
          shortcut: "Ctrl+,",
          action: () => openPermissionsModal(),
        },
        {
          label: "Thoát PicCrop",
          shortcut: "Alt+F4",
          action: () => api("/api/request-quit", {}),
        },
      ];
    }

    if (menuKey === "edit") {
      const urPlan = getUndoRedoPlan();
      return [
        {
          label: urPlan.undoKind === "fs" && urPlan.undoLabel ? `Hoàn tác: ${urPlan.undoLabel}` : "Hoàn tác",
          shortcut: "Ctrl+Z",
          disabled: !urPlan.undoKind,
          action: () => handleUndoAction(),
        },
        {
          label: urPlan.redoKind === "fs" && urPlan.redoLabel ? `Làm lại: ${urPlan.redoLabel}` : "Làm lại",
          shortcut: "Ctrl+Y",
          disabled: !urPlan.redoKind,
          action: () => handleRedoAction(),
        },
        { sep: true },
        {
          label: "Copy",
          shortcut: "Ctrl+C",
          disabled: !hasDocs,
          action: () => copyOrCutSelectedImages("copy"),
        },
        {
          label: "Cut",
          shortcut: "Ctrl+X",
          disabled: !hasDocs,
          action: () => copyOrCutSelectedImages("cut"),
        },
        {
          label: "Paste",
          shortcut: "Ctrl+V",
          disabled: !canPasteIntoCurrentFolder(),
          action: () => pasteImagesToFolder(),
        },
        {
          label: "Chọn tất cả",
          shortcut: "Ctrl+A",
          disabled: !hasDocs && dropoverItems.length === 0,
          action: () => handleSelectAllAction(),
        },
        {
          label: "Tìm thư mục / file…",
          shortcut: "Ctrl+F",
          action: () => focusFsSearch(),
        },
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
        { sep: true },
        { label: "Khôi phục mặc định…", action: () => resetAppDefaults() },
      ];
    }

    if (menuKey === "view") {
      return [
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

  const TRASH_PATH = "trash://";

  function isTrashPath(p) {
    return String(p || "").trim().toLowerCase() === TRASH_PATH;
  }

  function isTrashViewActive() {
    return isTrashPath(state.currentFolder);
  }

  const ftState = {
    favorites: [],
    cloudDrives: [],
    volumes: [],
    networkDrives: [],
    trash: { name: "Thùng rác", path: TRASH_PATH, icon: "trash", hasChildren: false },
    home: "",
    expanded: new Set(),
    childrenCache: new Map(), // path -> [{ name, path, hasChildren }]
    folderColors: {}, // normPathKey -> colorKey
  };

  const FOLDER_COLOR_OPTIONS = [
    { key: "red", label: "Đỏ", hex: "#ff3b30" },
    { key: "orange", label: "Cam", hex: "#ff9500" },
    { key: "yellow", label: "Vàng", hex: "#f5c200" },
    { key: "green", label: "Xanh lá", hex: "#30b650" },
    { key: "blue", label: "Xanh dương", hex: "#007aff" },
    { key: "purple", label: "Tím", hex: "#af52de" },
    { key: "pink", label: "Hồng", hex: "#ff2d55" },
    { key: "gray", label: "Xám", hex: "#8e8e93" },
  ];

  function normFolderPathKey(p) {
    if (!p) return "";
    const n = String(p).normalize("NFC").replace(/\\/g, "/");
    const trimmed = n.length > 1 ? n.replace(/\/+$/, "") : n;
    return trimmed.toLowerCase();
  }

  function getFolderColor(folderPath) {
    const key = normFolderPathKey(folderPath);
    if (!key) return "";
    return ftState.folderColors[key] || "";
  }

  async function setFolderColor(folderPath, colorKey) {
    if (!folderPath) return;
    const key = normFolderPathKey(folderPath);
    const col = String(colorKey || "").trim().toLowerCase();
    // Phản hồi tức thời 0ms trên cây thư mục
    if (col) {
      ftState.folderColors[key] = col;
    } else {
      delete ftState.folderColors[key];
    }
    renderFolderTree();
    try {
      const res = await api("/api/fs/folder-color", { path: folderPath, color: col });
      if (res && res.folderColors) {
        const nextMap = {};
        Object.entries(res.folderColors).forEach(([k, v]) => {
          nextMap[normFolderPathKey(k)] = v;
        });
        ftState.folderColors = nextMap;
        renderFolderTree();
      }
    } catch (err) {
      showToast(err.message || "Không lưu được màu thư mục.");
    }
  }

  function applyFolderSidebarWidth(px) {
    const w = Math.max(170, Math.min(480, Math.round(Number(px) || 232)));
    if (el.folderSidebar) {
      el.folderSidebar.style.setProperty("--folder-sidebar-w", `${w}px`);
    }
    if (state.settings) state.settings.folderSidebarWidth = w;
    try {
      localStorage.setItem("piccrop_folder_sidebar_w", String(w));
    } catch {}
    return w;
  }

  function setupFolderSidebarResizer() {
    const handle = el.folderSidebarResizer;
    if (!handle || !el.folderSidebar) return;
    let dragging = false;
    let startX = 0;
    let startW = 232;
    let latestW = 232;

    handle.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      dragging = true;
      startX = e.clientX;
      startW = el.folderSidebar.getBoundingClientRect().width || 232;
      latestW = startW;
      handle.classList.add("dragging");
      document.body.classList.add("resizing-sidebar");
      handle.setPointerCapture(e.pointerId);
    });

    handle.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      latestW = applyFolderSidebarWidth(startW + (e.clientX - startX));
    });

    const finishDrag = () => {
      if (!dragging) return;
      dragging = false;
      handle.classList.remove("dragging");
      document.body.classList.remove("resizing-sidebar");
      const savedW = Math.round(latestW);
      api("/api/settings", { folderSidebarWidth: savedW }).catch(() => {});
      if (state.quadCrop.active) setTimeout(drawQuadCanvas, 50);
    };

    handle.addEventListener("pointerup", finishDrag);
    handle.addEventListener("pointercancel", finishDrag);
    handle.addEventListener("dblclick", () => {
      const defW = applyFolderSidebarWidth(232);
      api("/api/settings", { folderSidebarWidth: defW }).catch(() => {});
    });
  }

  function syncFolderSidebarVisibility() {
    if (!el.folderSidebar) return;
    // Giữ nguyên cột duyệt thư mục khi xem hình đơn lẻ (chỉ ẩn khi chuyển sang Ghép ảnh hoặc người dùng bấm thu gọn)
    const hide = state.mode === "pdf" || state.folderSidebarCollapsed;
    el.folderSidebar.classList.toggle("hidden", hide);
    if (el.folderSidebarResizer) {
      el.folderSidebarResizer.classList.toggle("hidden", hide);
    }
    const mainCol = document.querySelector(".main-column");
    if (mainCol) mainCol.classList.toggle("sidebar-hidden", hide);
    if (el.btnShowFolderSidebar) {
      el.btnShowFolderSidebar.classList.toggle("hidden", !hide || state.mode === "pdf");
    }
    if (el.btnSingleShowSidebar) {
      el.btnSingleShowSidebar.classList.toggle("hidden", !hide);
    }
    if (el.btnToggleFolderSidebar) {
      el.btnToggleFolderSidebar.classList.toggle("active", !state.folderSidebarCollapsed);
    }
  }

  function ftIconSvg(kind) {
    if (kind === "gdrive") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="#1a73e8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="8.5 3 15.5 3 22 14.5 18.5 20.5 5.5 20.5 2 14.5 8.5 3"/><line x1="8.5" y1="3" x2="15" y2="14.5"/><line x1="2" y1="14.5" x2="22" y2="14.5"/><line x1="15.5" y1="3" x2="9" y2="14.5"/></svg>';
    }
    if (kind === "onedrive") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="#0078d4" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M18 10h-1.26A6 6 0 1 0 7 16h11a4 4 0 0 0 0-8z"/></svg>';
    }
    if (kind === "icloud") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a5 5 0 1 1 1.07-9.88A6 6 0 0 1 21 12.5 3.5 3.5 0 0 1 17.5 19z"/></svg>';
    }
    if (kind === "dropbox" || kind === "cloud") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="#0061ff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a5 5 0 1 1 1.07-9.88A6 6 0 0 1 21 12.5 3.5 3.5 0 0 1 17.5 19z"/></svg>';
    }
    if (kind === "network") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="8" rx="2"/><line x1="7" y1="8" x2="7.01" y2="8"/><line x1="12" y1="12" x2="12" y2="18"/><line x1="5" y1="18" x2="19" y2="18"/><circle cx="12" cy="18" r="1.5"/></svg>';
    }
    if (kind === "drive") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="13" width="20" height="7" rx="2"/><path d="M6 16.5h.01M10 16.5h.01"/><path d="M4 13 6.5 5h11L20 13"/></svg>';
    }
    if (kind === "home") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m3 10 9-7 9 7v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>';
    }
    if (kind === "trash") {
      return '<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>';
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
      if (data.favorites) ftState.favorites = data.favorites;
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
      if (data.favorites) ftState.favorites = data.favorites;
      applyServerState(data, true);
      renderFolderTree();
    } catch (err) {
      showToast(err.message || "Không chọn được thư mục mặc định.");
    }
  }

  window.__pickDefaultStartupFolder = pickDefaultStartupFolder;

  // ------------------------------------------------------------------
  // Kết nối ổ đĩa mạng, Copy / Cut / Paste ảnh & Tìm kiếm thư mục / file
  // ------------------------------------------------------------------

  let activeNavPane = "grid"; // "grid" | "tree"
  let searchPopoverActiveIdx = -1;
  let browseSeq = 0;
  let dragFavIdx = -1;
  let activeDragItems = null; // { items: [{ path, name, isDir, isImage, ext, fileSize }], source: "grid" | "sidebar" | "dropover" }
  let dropoverCollapseTimer = null;

  function beginInternalDrag(items, source) {
    if (!items || !items.length) return;
    activeDragItems = { items, source };
    if (el.dropoverShelf) el.dropoverShelf.classList.add("drag-hint");
  }

  function endInternalDrag() {
    activeDragItems = null;
    if (el.dropoverShelf) {
      el.dropoverShelf.classList.remove("drag-hint", "drag-over");
    }
    document.querySelectorAll(".drop-target-hover").forEach((n) => n.classList.remove("drop-target-hover"));
  }

  async function shareRawFilePaths(paths, anchorEl = null) {
    const valid = (paths || []).filter(Boolean);
    if (!valid.length) {
      showToast("Chưa có file nào để chia sẻ.");
      return;
    }
    if (window.webkit?.messageHandlers?.nativeBridge) {
      let x = window.innerWidth - 110;
      let y = 52;
      if (anchorEl && anchorEl.getBoundingClientRect) {
        const r = anchorEl.getBoundingClientRect();
        x = r.left + r.width / 2;
        y = r.top;
      }
      window.webkit.messageHandlers.nativeBridge.postMessage({
        action: "shareFiles",
        paths: valid,
        x,
        y,
      });
      return;
    }
    pendingWinSharePaths = valid;
    if (el.winShareSub) {
      el.winShareSub.textContent =
        valid.length > 1
          ? `Đã sẵn sàng ${valid.length} file để gửi sang Zalo, Mail, Telegram hoặc ứng dụng khác`
          : `File "${valid[0].split(/[\\/]/).pop() || ""}" đã sẵn sàng để gửi sang ứng dụng khác`;
    }
    if (el.winShareModalBackdrop) el.winShareModalBackdrop.classList.remove("hidden");
  }

  let conflictResolver = null;

  function closeConflictModal(choice = null) {
    if (el.conflictModalBackdrop) el.conflictModalBackdrop.classList.add("hidden");
    const r = conflictResolver;
    conflictResolver = null;
    if (r) r(choice);
  }

  function showConflictModal({ conflicts = [], hasFolderConflict = false, destName = "", totalSources = 1 }) {
    return new Promise((resolve) => {
      conflictResolver = resolve;
      const cnt = conflicts.length;
      const onlyFolders = cnt > 0 && conflicts.every((c) => c.isDir && c.destIsDir);
      const onlyFiles = cnt > 0 && conflicts.every((c) => !c.isDir);
      const allSameEntity = cnt > 0 && conflicts.every((c) => c.sameFile);

      if (el.conflictModalTitle) {
        if (cnt === 1) {
          el.conflictModalTitle.textContent = onlyFolders ? "Thư mục đã tồn tại" : "File đã tồn tại";
        } else {
          el.conflictModalTitle.textContent = onlyFolders
            ? `Phát hiện ${cnt} thư mục trùng lặp`
            : onlyFiles
              ? `Phát hiện ${cnt} file trùng lặp`
              : `Phát hiện ${cnt} mục trùng lặp`;
        }
      }
      if (el.conflictModalSub) {
        const names = conflicts.slice(0, 2).map((c) => `"${c.name}"`).join(", ");
        const extra = cnt > 2 ? ` và ${cnt - 2} mục khác` : "";
        el.conflictModalSub.textContent = `${names}${extra} đã có trong "${destName}". Bạn muốn xử lý thế nào?`;
      }
      if (el.btnConflictMerge) {
        el.btnConflictMerge.classList.toggle("hidden", !hasFolderConflict);
      }
      if (el.btnConflictOverwrite) {
        el.btnConflictOverwrite.classList.remove("hidden");
      }
      if (el.conflictOverwriteSub) {
        el.conflictOverwriteSub.textContent = allSameEntity
          ? "Giữ nguyên tại chỗ (file nguồn và đích cùng một vị trí)"
          : hasFolderConflict
            ? "Xóa mục cũ tại thư mục đích và thay thế hoàn toàn bằng mục mới"
            : "Thay thế file cũ tại thư mục đích bằng file mới";
      }
      if (el.btnConflictSkip) {
        el.btnConflictSkip.classList.toggle("hidden", totalSources <= 1);
      }
      if (el.conflictModalBackdrop) el.conflictModalBackdrop.classList.remove("hidden");
    });
  }

  async function executePasteWithConflictCheck({ mode, sourcePaths, destDir, busyMsg }) {
    const probe = await api(
      "/api/fs/paste",
      { mode, sourcePaths, destDir, conflictPolicy: "ask" },
      busyMsg
    );
    if (!probe || !probe.needsConflictResolution) {
      return probe;
    }
    const choice = await showConflictModal(probe);
    if (!choice) return null;
    return await api(
      "/api/fs/paste",
      { mode, sourcePaths, destDir, conflictPolicy: choice },
      choice === "merge" ? "Đang trộn thư mục…" : busyMsg
    );
  }

  async function restoreTrashDocs(docsOverride = null, { chooseDest = false, destDir = "" } = {}) {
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
    targets = targets.filter((d) => d && d.source === "trash");
    if (!targets.length) {
      showToast("Hãy chọn ít nhất 1 ảnh trong Thùng rác để khôi phục.");
      return;
    }
    try {
      const data = await api(
        "/api/fs/trash/restore",
        { ids: targets.map((d) => d.id), chooseDest: !!chooseDest, destDir: destDir || "" },
        "Đang khôi phục ảnh từ Thùng rác…"
      );
      if (data.cancelled) return;
      state.checkedIds.clear();
      if (data.documents && data.documents.length) {
        const nextIdx = Math.max(0, Math.min(data.selectedIndex, data.documents.length - 1));
        state.checkedIds.add(data.documents[nextIdx].id);
        state.lastCheckedIdx = nextIdx;
      }
      applyServerState(data, true);
      renderFolderTree();
    } catch (err) {
      showToast(err.message || "Không thể khôi phục ảnh từ Thùng rác.");
    }
  }

  async function purgeTrashDocs(docsOverride = null, { emptyAll = false } = {}) {
    hideContextMenu();
    let targets = Array.isArray(docsOverride) ? docsOverride.filter(Boolean) : [];
    if (!emptyAll && !targets.length) {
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
    if (!emptyAll && !targets.length) {
      showToast("Hãy chọn ảnh trong Thùng rác cần xóa vĩnh viễn.");
      return;
    }
    const title = emptyAll
      ? "Dọn sạch Thùng rác?"
      : targets.length > 1
        ? `Xóa vĩnh viễn ${targets.length} ảnh?`
        : "Xóa vĩnh viễn ảnh này?";
    const msg = emptyAll
      ? "Toàn bộ ảnh trong Thùng rác sẽ bị xóa vĩnh viễn khỏi máy tính và không thể khôi phục. Tiếp tục?"
      : targets.length === 1
        ? `File "${targets[0].name}" sẽ bị xóa vĩnh viễn và không thể khôi phục. Tiếp tục?`
        : `${targets.length} file ảnh đã chọn sẽ bị xóa vĩnh viễn và không thể khôi phục. Tiếp tục?`;
    const ok = await showConfirmModal(title, msg, "Xóa vĩnh viễn", true);
    if (!ok) return;
    try {
      const data = await api(
        "/api/fs/trash/purge",
        { ids: emptyAll ? [] : targets.map((d) => d.id), emptyAll: !!emptyAll },
        "Đang xóa vĩnh viễn khỏi Thùng rác…"
      );
      state.checkedIds.clear();
      if (data.documents && data.documents.length) {
        const nextIdx = Math.max(0, Math.min(data.selectedIndex, data.documents.length - 1));
        state.checkedIds.add(data.documents[nextIdx].id);
        state.lastCheckedIdx = nextIdx;
      }
      applyServerState(data, true);
      renderFolderTree();
    } catch (err) {
      showToast(err.message || "Không thể xóa vĩnh viễn ảnh trong Thùng rác.");
    }
  }

  async function dropInternalItemsIntoFolder(destDir, modifierOpts = false) {
    if (!activeDragItems || !activeDragItems.items.length || !destDir) return;
    const dragged = activeDragItems;
    const sources = dragged.items.map((it) => it.path).filter(Boolean);
    endInternalDrag();
    if (!sources.length) return;
    if (isTrashPath(destDir)) {
      const docSet = new Set(sources.map((p) => normFolderPathKey(p)));
      const matched = state.documents.filter((d) => d.filePath && docSet.has(normFolderPathKey(d.filePath)));
      if (matched.length) await deleteDocsFromComputer(matched);
      return;
    }
    if (isTrashViewActive() && dragged.source === "grid") {
      const docSet = new Set(sources.map((p) => normFolderPathKey(p)));
      const matched = state.documents.filter((d) => d.filePath && docSet.has(normFolderPathKey(d.filePath)));
      if (matched.length) {
        await restoreTrashDocs(matched, { destDir });
        return;
      }
    }
    // Từ kệ Dropover kéo vào thư mục: mặc định là COPY (giữ Shift nếu muốn di chuyển)
    // Từ lưới ảnh kéo vào thư mục: giữ nguyên di chuyển (giữ Option/Alt nếu muốn sao chép)
    let mode;
    if (dragged.source === "dropover") {
      const moveRequested = typeof modifierOpts === "object" ? !!modifierOpts.shiftKey : false;
      mode = moveRequested ? "cut" : "copy";
    } else {
      const copyRequested = typeof modifierOpts === "object" ? !!modifierOpts.altKey : !!modifierOpts;
      mode = copyRequested ? "copy" : "cut";
    }
    try {
      const data = await executePasteWithConflictCheck({
        mode,
        sourcePaths: sources,
        destDir,
        busyMsg: mode === "cut" ? "Đang di chuyển…" : "Đang sao chép…",
      });
      if (!data) return;
      if (data.favorites) ftState.favorites = data.favorites;
      if (data.folderColors) {
        const nextMap = {};
        Object.entries(data.folderColors).forEach(([k, v]) => {
          nextMap[normFolderPathKey(k)] = v;
        });
        ftState.folderColors = nextMap;
      }
      if (dragged.source === "dropover" && mode === "cut" && data.pastedCount > 0) {
        const movedKeys = new Set(sources.map((p) => normFolderPathKey(p)));
        state.dropover.items = state.dropover.items.filter((it) => !movedKeys.has(normFolderPathKey(it.path)));
        movedKeys.forEach((k) => state.dropover.selectedPaths.delete(k));
      }
      ftState.childrenCache.clear();
      applyServerState(data, true);
      renderFolderTree();
    } catch (err) {
      showToast(err.message || "Không thể sao chép / di chuyển vào thư mục này.");
    }
  }

  // ------------------------------------------------------------------
  // Vùng kệ Dropover nổi (Tự phóng to khi rê chuột hoặc kéo file tới)
  // ------------------------------------------------------------------

  function isDropoverExpanded() {
    return !!(
      el.dropoverShelf &&
      !el.dropoverShelf.classList.contains("hidden") &&
      (state.dropover.expanded || state.dropover.pinned)
    );
  }

  function setDropoverExpanded(exp) {
    state.dropover.expanded = !!exp;
    if (el.dropoverShelf) {
      el.dropoverShelf.classList.toggle("expanded", state.dropover.expanded || state.dropover.pinned);
    }
  }

  function getDropoverTargetItems() {
    if (state.dropover.selectedPaths.size > 0) {
      return state.dropover.items.filter((it) =>
        state.dropover.selectedPaths.has(normFolderPathKey(it.path))
      );
    }
    return [...state.dropover.items];
  }

  function selectAllDropoverItems() {
    state.dropover.items.forEach((it) => state.dropover.selectedPaths.add(normFolderPathKey(it.path)));
    renderDropoverShelf();
  }

  function clearDropoverSelection() {
    state.dropover.selectedPaths.clear();
    state.dropover.lastSelectedIdx = -1;
    renderDropoverShelf();
  }

  function toggleSelectAllDropoverItems() {
    if (!state.dropover.items.length) return;
    if (state.dropover.selectedPaths.size >= state.dropover.items.length) {
      clearDropoverSelection();
    } else {
      selectAllDropoverItems();
    }
  }

  window.__selectAll = () => {
    const activeEl = document.activeElement;
    const tag = activeEl?.tagName?.toUpperCase() || "";
    if (tag === "INPUT" || tag === "TEXTAREA") {
      if (typeof activeEl.select === "function") activeEl.select();
      return;
    }
    if (isDropoverExpanded() && state.dropover.items.length > 0) {
      selectAllDropoverItems();
      return;
    }
    if (state.mode === "edit" && state.viewMode === "grid" && state.documents.length > 0) {
      selectAllGridChecks();
    }
  };

  function addItemsToDropover(newItems) {
    if (!Array.isArray(newItems) || !newItems.length) return;
    const existing = new Set(state.dropover.items.map((it) => normFolderPathKey(it.path)));
    let added = 0;
    const dupNames = [];
    newItems.forEach((it) => {
      if (!it || !it.path) return;
      const k = normFolderPathKey(it.path);
      const dispName = it.name || it.path.split(/[\\/]/).filter(Boolean).pop() || it.path;
      if (existing.has(k)) {
        dupNames.push(dispName);
        return;
      }
      existing.add(k);
      state.dropover.items.push({
        path: it.path,
        name: dispName,
        isDir: !!it.isDir,
        isImage: !!it.isImage,
        ext: it.ext || "",
        fileSize: it.fileSize ?? null,
      });
      added++;
    });
    // Mặc định KHÔNG tự chọn mục nào vừa thêm vào kệ
    renderDropoverShelf();
    if (added > 0) {
      clearTimeout(dropoverCollapseTimer);
      setDropoverExpanded(true);
      const msg =
        dupNames.length > 0
          ? `Đã đưa ${added} mục vào kệ Dropover (${dupNames.length} mục đã có sẵn, bỏ qua).`
          : `Đã đưa ${added} mục vào kệ Dropover.`;
      showToast(msg);
      if (!state.dropover.pinned) {
        dropoverCollapseTimer = setTimeout(() => {
          if (el.dropoverShelf && !el.dropoverShelf.matches(":hover")) {
            setDropoverExpanded(false);
          }
        }, 1600);
      }
    } else if (dupNames.length > 0) {
      const msg =
        dupNames.length === 1
          ? `"${dupNames[0]}" đã có trong kệ Dropover rồi.`
          : `${dupNames.length} mục này đã có trong kệ Dropover rồi.`;
      showToast(msg);
    }
  }

  function renderDropoverShelf() {
    if (!el.dropoverShelf) return;
    const hideShelf = state.mode === "pdf" || state.quadCrop.active;
    el.dropoverShelf.classList.toggle("hidden", hideShelf);
    if (hideShelf) return;

    const items = state.dropover.items;
    const validKeys = new Set(items.map((it) => normFolderPathKey(it.path)));
    state.dropover.selectedPaths = new Set(
      [...state.dropover.selectedPaths].filter((k) => validKeys.has(k))
    );

    const count = items.length;
    const selCount = state.dropover.selectedPaths.size;
    el.dropoverShelf.classList.toggle("has-items", count > 0);
    el.dropoverShelf.classList.toggle("expanded", state.dropover.expanded || state.dropover.pinned);

    if (el.dropoverBadge) {
      el.dropoverBadge.textContent = String(count);
      el.dropoverBadge.classList.toggle("hidden", count === 0);
    }
    if (el.dropoverMeta) {
      if (count === 0) {
        el.dropoverMeta.textContent = "Kệ giữ tạm";
      } else if (selCount > 0) {
        el.dropoverMeta.textContent = `Đã chọn ${selCount} / ${count} mục`;
      } else {
        const totalBytes = items.reduce((acc, it) => acc + (Number(it.fileSize) || 0), 0);
        const szTxt = totalBytes > 0 ? ` • ${formatFileSize(totalBytes)}` : "";
        el.dropoverMeta.textContent = `${count} mục${szTxt}`;
      }
    }
    if (el.btnDropoverSelectAll) {
      el.btnDropoverSelectAll.classList.toggle("hidden", count === 0);
      const allSel = count > 0 && selCount >= count;
      el.btnDropoverSelectAll.textContent = allSel ? "Bỏ chọn" : "Chọn tất cả";
    }
    if (el.btnDropoverPin) {
      el.btnDropoverPin.classList.toggle("pinned", state.dropover.pinned);
      el.btnDropoverPin.title = state.dropover.pinned ? "Bỏ ghim kệ Dropover" : "Ghim mở cố định";
    }
    if (el.btnDropoverClear) {
      el.btnDropoverClear.classList.toggle("hidden", count === 0);
    }
    if (el.dropoverActions) {
      el.dropoverActions.classList.toggle("hidden", count === 0);
      const canDropHere = isLocalFolderActive();
      const targetItems = getDropoverTargetItems();
      if (el.btnDropoverCopyHere) {
        el.btnDropoverCopyHere.disabled = !canDropHere;
        el.btnDropoverCopyHere.textContent = selCount > 0 ? `Copy (${selCount})` : "Copy vào đây";
      }
      if (el.btnDropoverMoveHere) {
        el.btnDropoverMoveHere.disabled = !canDropHere;
        el.btnDropoverMoveHere.textContent = selCount > 0 ? `Di chuyển (${selCount})` : "Di chuyển vào đây";
      }
      if (el.btnDropoverShare) {
        el.btnDropoverShare.disabled = !targetItems.some((it) => !it.isDir);
      }
    }

    if (!el.dropoverItems) return;
    el.dropoverItems.innerHTML = "";
    el.dropoverItems.classList.toggle("is-grid", count > 0);
    if (count === 0) {
      el.dropoverItems.innerHTML =
        '<div class="dropover-empty">Kéo ảnh hoặc thư mục vào đây để giữ tạm khi di chuyển qua thư mục khác</div>';
      return;
    }

    const frag = document.createDocumentFragment();
    items.forEach((it, idx) => {
      const itemKey = normFolderPathKey(it.path);
      const isSelected = state.dropover.selectedPaths.has(itemKey);
      const card = document.createElement("div");
      card.className =
        "dropover-card" +
        (isSelected ? " selected" : "") +
        (it.isImage ? " is-landscape" : " is-non-image");
      card.draggable = true;
      card.title = `${it.name} — Bấm để chọn • Kéo thả vào thư mục để sao chép (⌘A / Ctrl+A chọn tất cả)`;

      if (it.isImage) {
        card.innerHTML = `
          <div class="dropover-thumb-box">
            <img class="dropover-thumb-img" src="/api/fs/thumb?path=${encodeURIComponent(it.path)}" alt="" draggable="false" loading="lazy" decoding="async" />
          </div>
          <span class="dropover-check" aria-hidden="true">✓</span>
          <button type="button" class="dropover-card-remove" title="Gỡ khỏi kệ Dropover">✕</button>
        `;
        const thumbImg = card.querySelector(".dropover-thumb-img");
        if (thumbImg) {
          const syncAr = () => {
            if (thumbImg.naturalWidth > 0 && thumbImg.naturalHeight > 0) {
              const natAr = Math.max(0.35, Math.min(2.8, thumbImg.naturalWidth / thumbImg.naturalHeight));
              card.style.setProperty("--ar", natAr.toFixed(4));
              card.classList.toggle("is-portrait", natAr < 0.99);
              card.classList.toggle("is-landscape", natAr >= 0.99);
            }
          };
          if (thumbImg.complete) syncAr();
          thumbImg.addEventListener("load", syncAr);
        }
      } else {
        const iconHtml = it.isDir
          ? `<svg class="dropover-folder-icon" style="width:36px;height:36px;" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.5"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`
          : `<span class="dropover-file-badge" style="width:36px;height:36px;font-size:10px;">${escapeHtml((it.ext || "FILE").slice(0, 4))}</span>`;
        card.innerHTML = `
          <div class="dropover-thumb-box">
            ${iconHtml}
            <span class="dropover-nonimg-name">${escapeHtml(it.name)}</span>
          </div>
          <span class="dropover-check" aria-hidden="true">✓</span>
          <button type="button" class="dropover-card-remove" title="Gỡ khỏi kệ Dropover">✕</button>
        `;
      }

      card.addEventListener("click", (ev) => {
        if (ev.target.closest(".dropover-card-remove")) return;
        ev.stopPropagation();
        if (ev.shiftKey && state.dropover.lastSelectedIdx >= 0 && state.dropover.lastSelectedIdx < items.length) {
          const lo = Math.min(state.dropover.lastSelectedIdx, idx);
          const hi = Math.max(state.dropover.lastSelectedIdx, idx);
          for (let i = lo; i <= hi; i++) {
            state.dropover.selectedPaths.add(normFolderPathKey(items[i].path));
          }
        } else {
          if (state.dropover.selectedPaths.has(itemKey)) {
            state.dropover.selectedPaths.delete(itemKey);
          } else {
            state.dropover.selectedPaths.add(itemKey);
          }
          state.dropover.lastSelectedIdx = idx;
        }
        renderDropoverShelf();
      });

      card.querySelector(".dropover-card-remove").onclick = (ev) => {
        ev.stopPropagation();
        state.dropover.selectedPaths.delete(itemKey);
        state.dropover.items.splice(idx, 1);
        renderDropoverShelf();
      };

      card.addEventListener("dblclick", async () => {
        if (it.isDir) {
          await browseFolderPath(it.path);
          await revealFolderInTree(it.path);
        } else if (it.isImage) {
          const parentDir = it.path.replace(/[\\/][^\\/]+$/, "");
          if (parentDir && state.currentFolder !== parentDir) {
            await browseFolderPath(parentDir);
          }
          const foundIdx = state.documents.findIndex(
            (d) => d.filePath && normFolderPathKey(d.filePath) === itemKey
          );
          if (foundIdx >= 0) {
            await selectImageByIndex(foundIdx, 0);
            enterSingleView();
          }
        }
      });

      card.addEventListener("dragstart", (e) => {
        // Nếu đang chọn nhiều mục và kéo 1 mục đã chọn -> kéo toàn bộ các mục đã chọn; ngược lại kéo riêng mục này
        const dragList =
          isSelected && state.dropover.selectedPaths.size > 1
            ? items.filter((x) => state.dropover.selectedPaths.has(normFolderPathKey(x.path)))
            : [it];
        beginInternalDrag(dragList, "dropover");
        e.dataTransfer.effectAllowed = "copyMove";
        e.dataTransfer.setData("text/plain", dragList.map((x) => x.path).join("\n"));
      });
      card.addEventListener("dragend", () => endInternalDrag());

      frag.appendChild(card);
    });
    el.dropoverItems.appendChild(frag);
  }

  function setupDropoverShelf() {
    if (!el.dropoverShelf) return;

    // Tự phóng to ngay khi rê chuột vào vùng Dropover
    el.dropoverShelf.addEventListener("mouseenter", () => {
      clearTimeout(dropoverCollapseTimer);
      setDropoverExpanded(true);
    });

    el.dropoverShelf.addEventListener("mouseleave", () => {
      if (state.dropover.pinned) return;
      clearTimeout(dropoverCollapseTimer);
      dropoverCollapseTimer = setTimeout(() => {
        if (!state.dropover.pinned && el.dropoverShelf && !el.dropoverShelf.classList.contains("drag-over")) {
          setDropoverExpanded(false);
        }
      }, 280);
    });

    if (el.dropoverPill) {
      el.dropoverPill.onclick = () => {
        clearTimeout(dropoverCollapseTimer);
        setDropoverExpanded(true);
      };
    }

    // Tự phóng to tức thì khi kéo ảnh / thư mục tới gần
    el.dropoverShelf.addEventListener("dragenter", (e) => {
      if (!activeDragItems && !e.dataTransfer?.types?.includes("Files")) return;
      e.preventDefault();
      e.stopPropagation();
      clearTimeout(dropoverCollapseTimer);
      el.dropoverShelf.classList.add("drag-over");
      setDropoverExpanded(true);
    });

    el.dropoverShelf.addEventListener("dragover", (e) => {
      if (!activeDragItems && !e.dataTransfer?.types?.includes("Files")) return;
      e.preventDefault();
      e.stopPropagation();
      e.dataTransfer.dropEffect = "copy";
      el.dropoverShelf.classList.add("drag-over");
      setDropoverExpanded(true);
    });

    el.dropoverShelf.addEventListener("dragleave", (e) => {
      if (el.dropoverShelf.contains(e.relatedTarget)) return;
      el.dropoverShelf.classList.remove("drag-over");
      if (!state.dropover.pinned) {
        clearTimeout(dropoverCollapseTimer);
        dropoverCollapseTimer = setTimeout(() => {
          if (!state.dropover.pinned && el.dropoverShelf && !el.dropoverShelf.matches(":hover")) {
            setDropoverExpanded(false);
          }
        }, 320);
      }
    });

    el.dropoverShelf.addEventListener("drop", async (e) => {
      e.preventDefault();
      e.stopPropagation();
      el.dropoverShelf.classList.remove("drag-over");
      if (activeDragItems && activeDragItems.source !== "dropover") {
        const items = activeDragItems.items;
        endInternalDrag();
        addItemsToDropover(items);
        return;
      }
      endInternalDrag();
      const osFiles = Array.from(e.dataTransfer?.files || []);
      const nativePaths = osFiles.map((f) => f.path).filter(Boolean);
      if (nativePaths.length) {
        try {
          const res = await api("/api/fs/inspect-paths", { paths: nativePaths });
          if (res.items && res.items.length) addItemsToDropover(res.items);
        } catch {}
      }
    });

    // Cho phép kéo từ kệ Dropover thả thẳng vào vùng lưới ảnh của thư mục đang mở (mặc định COPY)
    if (el.gridWrap) {
      el.gridWrap.addEventListener("dragover", (e) => {
        if (!activeDragItems || activeDragItems.source !== "dropover") return;
        if (!isLocalFolderActive()) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = e.shiftKey ? "move" : "copy";
      });
      el.gridWrap.addEventListener("drop", async (e) => {
        if (!activeDragItems || activeDragItems.source !== "dropover") return;
        if (!isLocalFolderActive()) return;
        e.preventDefault();
        e.stopPropagation();
        await dropInternalItemsIntoFolder(state.currentFolder, { shiftKey: e.shiftKey, altKey: e.altKey });
      });
    }

    if (el.btnDropoverSelectAll) {
      el.btnDropoverSelectAll.onclick = () => toggleSelectAllDropoverItems();
    }

    if (el.btnDropoverPin) {
      el.btnDropoverPin.onclick = () => {
        state.dropover.pinned = !state.dropover.pinned;
        if (state.dropover.pinned) setDropoverExpanded(true);
        renderDropoverShelf();
      };
    }

    if (el.btnDropoverClear) {
      el.btnDropoverClear.onclick = () => {
        state.dropover.items = [];
        state.dropover.selectedPaths.clear();
        state.dropover.lastSelectedIdx = -1;
        renderDropoverShelf();
      };
    }

    const applyDropoverToCurrent = async (mode) => {
      if (!isLocalFolderActive() || !state.dropover.items.length) return;
      const targetItems = getDropoverTargetItems();
      if (!targetItems.length) return;
      const sources = targetItems.map((it) => it.path);
      try {
        const data = await executePasteWithConflictCheck({
          mode,
          sourcePaths: sources,
          destDir: state.currentFolder,
          busyMsg: mode === "cut" ? "Đang di chuyển từ Dropover…" : "Đang sao chép từ Dropover…",
        });
        if (!data) return;
        if (data.favorites) ftState.favorites = data.favorites;
        if (data.folderColors) {
          const nextMap = {};
          Object.entries(data.folderColors).forEach(([k, v]) => {
            nextMap[normFolderPathKey(k)] = v;
          });
          ftState.folderColors = nextMap;
        }
        if (mode === "cut" && (data.pastedCount > 0 || data.skippedCount > 0)) {
          const movedKeys = new Set(sources.map((p) => normFolderPathKey(p)));
          state.dropover.items = state.dropover.items.filter((it) => !movedKeys.has(normFolderPathKey(it.path)));
          movedKeys.forEach((k) => state.dropover.selectedPaths.delete(k));
        }
        ftState.childrenCache.clear();
        applyServerState(data, true);
        renderFolderTree();
      } catch (err) {
        showToast(err.message || "Không thể thực hiện thao tác Dropover.");
      }
    };

    if (el.btnDropoverMoveHere) {
      el.btnDropoverMoveHere.onclick = () => applyDropoverToCurrent("cut");
    }
    if (el.btnDropoverCopyHere) {
      el.btnDropoverCopyHere.onclick = () => applyDropoverToCurrent("copy");
    }
    if (el.btnDropoverShare) {
      el.btnDropoverShare.onclick = () => {
        const filePaths = getDropoverTargetItems().filter((it) => !it.isDir).map((it) => it.path);
        shareRawFilePaths(filePaths, el.btnDropoverShare);
      };
    }
  }

  function normSearchText(text) {
    return String(text || "")
      .normalize("NFC")
      .toLowerCase()
      .replace(/đ/g, "d")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[_\-./\\()[\]{}|,]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function matchesSearchQuery(name, rawQuery) {
    const q = String(rawQuery || "").trim();
    if (!q) return true;
    const nameNfc = String(name || "").normalize("NFC").toLowerCase();
    const qNfc = q.normalize("NFC").toLowerCase();
    if (nameNfc.includes(qNfc)) return true;

    const nameNorm = normSearchText(name);
    const qNorm = normSearchText(q);
    if (!qNorm) return true;
    if (nameNorm.includes(qNorm)) return true;

    const nameCompact = nameNorm.replace(/\s+/g, "");
    const qCompact = qNorm.replace(/\s+/g, "");
    if (qCompact && nameCompact.includes(qCompact)) return true;

    const tokens = qNorm.split(" ").filter(Boolean);
    if (tokens.length > 1 && tokens.every((tok) => nameNorm.includes(tok))) return true;
    return false;
  }

  function isLocalFolderActive() {
    return !!(state.currentFolder && !isTrashPath(state.currentFolder));
  }

  function canPasteIntoFolder(folderPath) {
    return !!(folderPath && !isTrashPath(folderPath) && state.fileClipboard.paths.length > 0);
  }

  function canPasteIntoCurrentFolder() {
    return canPasteIntoFolder(state.currentFolder);
  }

  function openConnectNetworkModal() {
    hideContextMenu();
    const h2 = el.newFolderModalBackdrop.querySelector("h2");
    if (h2) h2.textContent = "Kết nối ổ đĩa mạng";
    const isWin = state.platform === "win32";
    if (el.newFolderSub) {
      el.newFolderSub.textContent = isWin
        ? "Nhập đường dẫn chia sẻ mạng (VD: \\\\192.168.1.10\\Photos hoặc Z:\\)"
        : "Nhập địa chỉ máy chủ mạng (VD: smb://192.168.1.10/Share hoặc /Volumes/TenO)";
    }
    el.inpNewFolder.placeholder = isWin ? "\\\\192.168.1.10\\Share" : "smb://192.168.1.10/Share";
    el.inpNewFolder.value = "";
    el.btnConfirmNewFolder.textContent = "Kết nối";
    el.newFolderModalBackdrop.classList.remove("hidden");
    requestAnimationFrame(() => el.inpNewFolder.focus());
  }

  function closeNewFolderModal() {
    el.newFolderModalBackdrop.classList.add("hidden");
  }

  async function confirmCreateNewFolder() {
    const val = el.inpNewFolder.value.trim();
    if (!val) {
      el.inpNewFolder.focus();
      return;
    }
    try {
      const res = await api("/api/fs/connect-network", { address: val }, "Đang kết nối ổ đĩa mạng…");
      closeNewFolderModal();
      if (res.opened) {
        state.mode = "edit";
        state.viewMode = "grid";
        state.checkedIds.clear();
        if (res.documents && res.documents.length) {
          state.checkedIds.add(res.documents[0].id);
          state.lastCheckedIdx = 0;
        }
        applyServerState(res, true);
        await initFolderTree(false);
      } else {
        showToast(res.message || "Đã gửi yêu cầu kết nối ổ đĩa mạng.");
      }
    } catch (err) {
      showToast(err.message || "Không thể kết nối ổ đĩa mạng.");
    }
  }

  function copyOrCutSelectedImages(mode) {
    const targets = getSaveTargetDocs();
    const localDocs = targets.filter((d) => d && d.filePath);
    if (!localDocs.length) {
      showToast(
        targets.length
          ? "Sao chép / Cắt file chỉ áp dụng cho ảnh trong thư mục trên máy tính."
          : "Chưa chọn ảnh nào."
      );
      return;
    }
    state.fileClipboard = {
      mode: mode === "cut" ? "cut" : "copy",
      kind: "file",
      paths: localDocs.map((d) => d.filePath),
      names: localDocs.map((d) => d.name),
    };
    renderPhotoGrid();
    renderFolderTree();
    const pasteKey = state.platform === "darwin" ? "⌘V" : "Ctrl+V";
    const verb = mode === "cut" ? "Cut" : "Copy";
    showToast(
      `Đã ${verb} ${localDocs.length} ảnh — chuyển sang thư mục đích rồi bấm ${pasteKey} để Paste.`
    );
  }

  async function pasteImagesToFolder(destDir = null) {
    const targetDir = destDir || state.currentFolder;
    if (!canPasteIntoFolder(targetDir)) {
      if (!state.fileClipboard.paths.length) {
        showToast("Chưa có ảnh nào được Copy hoặc Cut.");
      } else {
        showToast("Hãy chọn một thư mục trên máy tính để dán.");
      }
      return;
    }

    const mode = state.fileClipboard.mode || "copy";
    const isFolderClip = state.fileClipboard.kind === "folder";
    const sources = [...state.fileClipboard.paths];
    const busyMsg = isFolderClip
      ? mode === "cut"
        ? "Đang di chuyển thư mục…"
        : "Đang sao chép thư mục…"
      : mode === "cut"
        ? "Đang di chuyển ảnh…"
        : "Đang sao chép ảnh…";
    try {
      const data = await executePasteWithConflictCheck({
        mode,
        sourcePaths: sources,
        destDir: targetDir,
        busyMsg,
      });
      if (!data) return;
      if (mode === "cut" && (data.pastedCount > 0 || data.skippedCount > 0)) {
        state.fileClipboard = { mode: null, kind: null, paths: [], names: [] };
      }
      if (data.favorites) ftState.favorites = data.favorites;
      if (data.folderColors) {
        const nextMap = {};
        Object.entries(data.folderColors).forEach(([k, v]) => {
          nextMap[normFolderPathKey(k)] = v;
        });
        ftState.folderColors = nextMap;
      }
      const pastedSet = new Set(data.pastedPaths || []);
      applyServerState(data, true);
      if (data.pastedFolders > 0) {
        ftState.childrenCache.clear();
        ftState.expanded.add(targetDir);
        try {
          const ch = await api(`/api/fs/children?path=${encodeURIComponent(targetDir)}`);
          ftState.childrenCache.set(targetDir, ch.folders || []);
        } catch {}
        if (data.pastedPaths && data.pastedPaths.length) {
          await revealFolderInTree(data.pastedPaths[0]);
        } else {
          renderFolderTree();
        }
        return;
      }
      if (pastedSet.size > 0 && state.currentFolder === targetDir) {
        const matched = state.documents.filter((d) => d.filePath && pastedSet.has(d.filePath));
        if (matched.length) {
          state.checkedIds = new Set(matched.map((d) => d.id));
          const firstIdx = state.documents.findIndex((d) => d.id === matched[0].id);
          if (firstIdx >= 0) {
            state.lastCheckedIdx = firstIdx;
            if (firstIdx !== state.selectedIndex) {
              const sel = await api("/api/select", { index: firstIdx });
              applyServerState(sel, false);
            } else {
              renderAll();
            }
          }
        }
      }
      renderFolderTree();
    } catch (err) {
      showToast(err.message || "Không thể dán vào thư mục đích.");
    }
  }

  function showPopupContextMenu(clientX, clientY, items) {
    el.imgContextMenu.innerHTML = "";
    items.forEach((it) => {
      if (it.sep) {
        const sep = document.createElement("div");
        sep.className = "ctx-sep";
        el.imgContextMenu.appendChild(sep);
        return;
      }
      if (it.colorPicker) {
        const sec = document.createElement("div");
        sec.className = "ctx-color-section";
        const lbl = document.createElement("div");
        lbl.className = "ctx-color-label";
        lbl.textContent = it.label || "Tô màu thư mục";
        const row = document.createElement("div");
        row.className = "ctx-color-swatches";
        const currentCol = it.currentColor || "";
        FOLDER_COLOR_OPTIONS.forEach((opt) => {
          const sw = document.createElement("button");
          sw.type = "button";
          sw.className = "ctx-color-swatch" + (currentCol === opt.key ? " selected" : "");
          sw.style.background = opt.hex;
          sw.title = opt.label;
          sw.onclick = (ev) => {
            ev.stopPropagation();
            hideContextMenu();
            it.onPick(currentCol === opt.key ? "" : opt.key);
          };
          row.appendChild(sw);
        });
        if (currentCol) {
          const rst = document.createElement("button");
          rst.type = "button";
          rst.className = "ctx-color-swatch swatch-reset";
          rst.textContent = "✕";
          rst.title = "Bỏ tô màu (về mặc định)";
          rst.onclick = (ev) => {
            ev.stopPropagation();
            hideContextMenu();
            it.onPick("");
          };
          row.appendChild(rst);
        }
        sec.appendChild(lbl);
        sec.appendChild(row);
        el.imgContextMenu.appendChild(sec);
        return;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ctx-item" + (it.danger ? " danger" : "");
      if (it.disabled) btn.disabled = true;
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
    if (x + menuRect.width + pad > window.innerWidth) x = Math.max(pad, window.innerWidth - menuRect.width - pad);
    if (y + menuRect.height + pad > window.innerHeight) y = Math.max(pad, window.innerHeight - menuRect.height - pad);
    el.imgContextMenu.style.left = `${x}px`;
    el.imgContextMenu.style.top = `${y}px`;
  }

  function openGridEmptyContextMenu(clientX, clientY) {
    const items = [];
    if (canPasteIntoCurrentFolder()) {
      items.push({
        label: "Paste",
        shortcut: state.platform === "darwin" ? "⌘V" : "Ctrl+V",
        action: () => pasteImagesToFolder(state.currentFolder),
      });
    }
    if (items.length) items.push({ sep: true });
    if (state.documents.length) {
      items.push({
        label: "Chọn tất cả ảnh",
        shortcut: state.platform === "darwin" ? "⌘A" : "Ctrl+A",
        action: () => selectAllGridChecks(),
      });
    }
    items.push({
      label: "Làm mới thư mục",
      action: () => el.btnRefreshFolder?.click(),
    });
    showPopupContextMenu(clientX, clientY, items);
  }

  let fsSearchTimer = null;

  function hideFsSearchPopover() {
    if (el.fsSearchPopover) el.fsSearchPopover.classList.add("hidden");
    searchPopoverActiveIdx = -1;
  }

  function focusFsSearch() {
    if (state.mode === "pdf") switchMode("edit");
    if (state.folderSidebarCollapsed) {
      state.folderSidebarCollapsed = false;
      syncFolderSidebarVisibility();
    }
    if (el.fsSearchInput) {
      el.fsSearchInput.focus();
      el.fsSearchInput.select();
      if ((state.fsSearch.query || "").trim()) {
        renderFsSearchPopover();
      }
    }
  }

  window.__focusFsSearch = focusFsSearch;

  function clearFsSearch() {
    clearTimeout(fsSearchTimer);
    state.fsSearch.query = "";
    state.fsSearch.loading = false;
    state.fsSearch.folders = [];
    state.fsSearch.files = [];
    if (el.fsSearchInput) el.fsSearchInput.value = "";
    if (el.btnClearFsSearch) el.btnClearFsSearch.classList.add("hidden");
    hideFsSearchPopover();
    renderPhotoGrid();
    renderFolderBreadcrumb();
  }

  function triggerFsSearch(rawQuery) {
    const q = String(rawQuery || "").trim();
    state.fsSearch.query = q;
    searchPopoverActiveIdx = -1;
    if (el.btnClearFsSearch) el.btnClearFsSearch.classList.toggle("hidden", !q);
    renderPhotoGrid();
    renderFolderBreadcrumb();

    clearTimeout(fsSearchTimer);
    if (!q) {
      state.fsSearch.loading = false;
      state.fsSearch.folders = [];
      state.fsSearch.files = [];
      hideFsSearchPopover();
      return;
    }

    state.fsSearch.loading = true;
    renderFsSearchPopover();
    const seq = ++state.fsSearch.reqSeq;
    fsSearchTimer = setTimeout(async () => {
      try {
        // Không giới hạn root cứng để backend tự quét thư mục hiện tại + Yêu thích + Đám mây (bỏ dấu & có dấu tiếng Việt)
        const res = await api(`/api/fs/search?q=${encodeURIComponent(q)}`);
        if (seq !== state.fsSearch.reqSeq) return;
        state.fsSearch.folders = res.folders || [];
        state.fsSearch.files = res.files || [];
      } catch {
        if (seq !== state.fsSearch.reqSeq) return;
        state.fsSearch.folders = [];
        state.fsSearch.files = [];
      } finally {
        if (seq === state.fsSearch.reqSeq) {
          state.fsSearch.loading = false;
          renderFsSearchPopover();
        }
      }
    }, 140);
  }

  function updateSearchPopoverHighlight() {
    if (!el.fsSearchPopover) return;
    const rows = [...el.fsSearchPopover.querySelectorAll(".ft-search-row")];
    rows.forEach((r, idx) => {
      const isAct = idx === searchPopoverActiveIdx;
      r.classList.toggle("kbd-active", isAct);
      if (isAct) r.scrollIntoView({ block: "nearest" });
    });
  }

  function renderFsSearchPopover() {
    if (!el.fsSearchPopover) return;
    const q = (state.fsSearch.query || "").trim();
    if (!q) {
      hideFsSearchPopover();
      return;
    }

    el.fsSearchPopover.innerHTML = "";
    el.fsSearchPopover.classList.remove("hidden");

    // 1. Gộp thư mục Yêu thích, Đám mây, Ổ đĩa & kết quả sâu từ backend (khớp cả có dấu & không dấu tiếng Việt)
    const matchedFolders = [];
    const seenFolderPath = new Set();
    const pushFolder = (name, path, parentName) => {
      const key = (path || "").toLowerCase();
      if (!key || seenFolderPath.has(key)) return;
      seenFolderPath.add(key);
      matchedFolders.push({ name, path, parentName });
    };
    ftState.favorites.forEach((fav) => {
      if (matchesSearchQuery(fav.name, q)) pushFolder(fav.name, fav.path, "Yêu thích");
    });
    ftState.cloudDrives.forEach((cd) => {
      if (matchesSearchQuery(cd.name, q)) pushFolder(cd.name, cd.path, "Đám mây");
    });
    ftState.volumes.forEach((vol) => {
      if (matchesSearchQuery(vol.name, q)) pushFolder(vol.name, vol.path, "Thiết bị");
    });
    ftState.networkDrives.forEach((nd) => {
      if (matchesSearchQuery(nd.name, q)) pushFolder(nd.name, nd.path, "Thiết bị");
    });
    state.fsSearch.folders.forEach((f) => pushFolder(f.name, f.path, f.parentName || ""));

    // 2. Gộp ảnh ngay trong thư mục đang mở (tức thời 0ms) + ảnh từ toàn bộ cây tìm kiếm backend
    const matchedFiles = [];
    const seenFilePath = new Set();
    const pushFile = (item) => {
      const key = (item.path || item.docId || item.name || "").toLowerCase();
      if (!key || seenFilePath.has(key)) return;
      seenFilePath.add(key);
      matchedFiles.push(item);
    };
    const curDirLabel = state.currentFolder
      ? state.currentFolder.split(/[\\/]/).filter(Boolean).pop() || state.currentFolder
      : "Thư mục hiện tại";
    state.documents.forEach((doc) => {
      if (matchesSearchQuery(doc.name, q)) {
        pushFile({
          name: doc.name,
          path: doc.filePath || "",
          dirPath: state.currentFolder || "",
          dirName: curDirLabel,
          fileSize: doc.fileSize,
          docId: doc.id,
        });
      }
    });
    (state.fsSearch.files || []).forEach((file) => pushFile(file));

    if (matchedFolders.length) {
      const t = document.createElement("div");
      t.className = "ft-section-title";
      t.textContent = `Thư mục (${matchedFolders.length})`;
      el.fsSearchPopover.appendChild(t);

      matchedFolders.slice(0, 30).forEach((f) => {
        const row = document.createElement("div");
        row.className = "ft-search-row";
        row.title = f.path;
        row.innerHTML = `${ftIconSvg("folder")}<div class="ft-search-text"><span class="ft-search-name">${escapeHtml(
          f.name
        )}</span>${f.parentName ? `<span class="ft-search-meta">${escapeHtml(f.parentName)}</span>` : ""}</div>`;
        row.onclick = async () => {
          clearFsSearch();
          activeNavPane = "grid";
          await browseFolderPath(f.path);
          await revealFolderInTree(f.path);
        };
        row.addEventListener("contextmenu", (e) => {
          e.preventDefault();
          e.stopPropagation();
          openFolderContextMenu(e.clientX, e.clientY, f.path, f.name);
        });
        el.fsSearchPopover.appendChild(row);
      });
    }

    if (matchedFiles.length) {
      const t = document.createElement("div");
      t.className = "ft-section-title";
      t.textContent = `File ảnh (${matchedFiles.length})`;
      el.fsSearchPopover.appendChild(t);

      matchedFiles.slice(0, 45).forEach((file) => {
        const row = document.createElement("div");
        row.className = "ft-search-row";
        row.title = file.path || file.name;
        const sizeLabel = formatFileSize(file.fileSize);
        const sub = [file.dirName, sizeLabel].filter(Boolean).join(" • ");
        row.innerHTML = `<svg class="ft-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/></svg><div class="ft-search-text"><span class="ft-search-name">${escapeHtml(
          file.name
        )}</span>${sub ? `<span class="ft-search-meta">${escapeHtml(sub)}</span>` : ""}</div>`;
        row.onclick = async () => {
          const targetFilePath = file.path;
          const targetDocId = file.docId || "";
          const targetDir = file.dirPath;
          clearFsSearch();
          activeNavPane = "grid";
          if (targetDir && state.currentFolder !== targetDir) {
            await browseFolderPath(targetDir, { force: false });
          }
          if (targetDir) {
            await revealFolderInTree(targetDir);
          }
          const idx = state.documents.findIndex(
            (d) => (targetFilePath && d.filePath === targetFilePath) || (targetDocId && d.id === targetDocId)
          );
          if (idx >= 0) {
            state.checkedIds = new Set([state.documents[idx].id]);
            state.lastCheckedIdx = idx;
            const d = await api("/api/select", { index: idx });
            applyServerState(d, false);
            requestAnimationFrame(() => {
              const card = el.photoGrid.querySelector(
                `.photo-card[data-doc-id="${CSS.escape(state.documents[idx].id)}"]`
              );
              if (card) card.scrollIntoView({ block: "center", behavior: "smooth" });
            });
          }
        };
        el.fsSearchPopover.appendChild(row);
      });
    }

    if (state.fsSearch.loading && (matchedFolders.length || matchedFiles.length)) {
      const hint = document.createElement("div");
      hint.className = "ft-search-empty";
      hint.style.padding = "8px 10px";
      hint.textContent = "Đang tìm thêm trong các thư mục con…";
      el.fsSearchPopover.appendChild(hint);
    }

    if (!matchedFolders.length && !matchedFiles.length) {
      const empty = document.createElement("div");
      empty.className = "ft-search-empty";
      empty.textContent = state.fsSearch.loading
        ? "Đang tìm kiếm…"
        : `Không tìm thấy thư mục hay file ảnh khớp "${q}"`;
      el.fsSearchPopover.appendChild(empty);
    }

    if (searchPopoverActiveIdx >= 0) {
      updateSearchPopoverHighlight();
    }
  }

  function isFavoriteFolder(folderPath) {
    if (!folderPath) return false;
    const norm = normFolderPathKey(folderPath);
    return ftState.favorites.some((f) => normFolderPathKey(f.path || "") === norm);
  }

  async function addFavoriteFolder(folderPath, name = "") {
    try {
      const res = await api("/api/fs/favorites/add", { path: folderPath, name });
      if (res.favorites) ftState.favorites = res.favorites;
      renderFolderTree();
      if (res.message) showToast(res.message);
    } catch (err) {
      showToast(err.message || "Không thêm được vào mục Yêu thích.");
    }
  }

  async function removeFavoriteFolder(folderPath) {
    try {
      const res = await api("/api/fs/favorites/remove", { path: folderPath });
      if (res.favorites) ftState.favorites = res.favorites;
      renderFolderTree();
      if (res.message) showToast(res.message);
    } catch (err) {
      showToast(err.message || "Không gỡ được khỏi mục Yêu thích.");
    }
  }

  async function pickAndAddFavoriteFolder() {
    try {
      const res = await api("/api/fs/favorites/pick", {});
      if (res.cancelled) return;
      if (res.favorites) ftState.favorites = res.favorites;
      renderFolderTree();
      if (res.message) showToast(res.message);
    } catch (err) {
      showToast(err.message || "Không thêm được thư mục vào Yêu thích.");
    }
  }

  function isRootDrivePath(p) {
    if (!p) return true;
    const cleaned = String(p).replace(/\\/g, "/");
    return cleaned === "/" || /^[a-z]:\/?$/i.test(cleaned);
  }

  function openFolderContextMenu(clientX, clientY, folderPath, label = "") {
    if (!folderPath) return;
    const isDef = isDefaultStartupFolder(folderPath);
    const isFav = isFavoriteFolder(folderPath);
    const items = [
      ...(canPasteIntoFolder(folderPath)
        ? [
            {
              label: "Paste",
              action: () => pasteImagesToFolder(folderPath),
            },
            { sep: true },
          ]
        : []),
      isFav
        ? {
            label: "Gỡ khỏi mục Yêu thích",
            action: () => removeFavoriteFolder(folderPath),
          }
        : {
            label: "♥ Thêm vào mục Yêu thích",
            action: () => addFavoriteFolder(folderPath, label),
          },
      isDef
        ? {
            label: "Bỏ đặt làm thư mục mặc định",
            action: () => setDefaultStartupFolder("", ""),
          }
        : {
            label: "Đặt làm thư mục mặc định",
            action: () => setDefaultStartupFolder(folderPath, label),
          },
      { sep: true },
      {
        colorPicker: true,
        label: "Tô màu thư mục",
        currentColor: getFolderColor(folderPath),
        onPick: (colKey) => setFolderColor(folderPath, colKey),
      },
    ];

    showPopupContextMenu(clientX, clientY, items);
  }

  function renderFolderTreeNode(node, depth = 0, opts = {}) {
    const wrap = document.createElement("div");
    wrap.className = "ft-node";

    const isExpanded = ftState.expanded.has(node.path);
    const isActive =
      state.currentFolder && normFolderPathKey(state.currentFolder) === normFolderPathKey(node.path);
    const isDef = isDefaultStartupFolder(node.path);
    const folderColor = getFolderColor(node.path);

    const row = document.createElement("div");
    row.className =
      "ft-row" +
      (isActive ? " active" : "") +
      (folderColor ? " has-folder-color" : "");
    row.dataset.path = node.path;
    row.dataset.hasChildren = node.hasChildren ? "1" : "0";
    if (folderColor) row.dataset.folderColor = folderColor;
    row.style.paddingLeft = `${6 + depth * 14}px`;
    row.title = isDef ? `${node.path} (Thư mục mặc định khi mở)` : node.path;

    // Cho phép kéo thả sắp xếp mục Yêu thích & kéo thư mục vào kệ Dropover + thả ảnh/file vào bất kỳ thư mục nào trên cây
    const canDragAsFolder = !isRootDrivePath(node.path);
    if (opts.isFavRoot && typeof opts.favIndex === "number") {
      const myIdx = opts.favIndex;
      row.draggable = true;
      row.addEventListener("dragstart", (e) => {
        dragFavIdx = myIdx;
        if (canDragAsFolder) {
          beginInternalDrag(
            [{ path: node.path, name: node.name, isDir: true, isImage: false, ext: "", fileSize: null }],
            "sidebar"
          );
        }
        row.classList.add("fav-dragging");
        e.dataTransfer.effectAllowed = "copyMove";
        e.dataTransfer.setData("text/plain", `fav:${myIdx}`);
      });
      row.addEventListener("dragover", (e) => {
        if (dragFavIdx >= 0 && dragFavIdx !== myIdx) {
          e.preventDefault();
          e.dataTransfer.dropEffect = "move";
          const r = row.getBoundingClientRect();
          const isTop = e.clientY < r.top + r.height / 2;
          row.classList.toggle("fav-drag-over-top", isTop);
          row.classList.toggle("fav-drag-over-bottom", !isTop);
          return;
        }
        if (activeDragItems && dragFavIdx < 0) {
          if (activeDragItems.items.some((it) => normFolderPathKey(it.path) === normFolderPathKey(node.path))) return;
          e.preventDefault();
          e.dataTransfer.dropEffect =
            activeDragItems.source === "dropover"
              ? e.shiftKey
                ? "move"
                : "copy"
              : e.altKey
                ? "copy"
                : "move";
          row.classList.add("drop-target-hover");
        }
      });
      row.addEventListener("dragleave", () => {
        row.classList.remove("fav-drag-over-top", "fav-drag-over-bottom", "drop-target-hover");
      });
      row.addEventListener("drop", async (e) => {
        const isTop = row.classList.contains("fav-drag-over-top");
        row.classList.remove("fav-drag-over-top", "fav-drag-over-bottom", "drop-target-hover");
        if (dragFavIdx >= 0 && dragFavIdx !== myIdx) {
          e.preventDefault();
          e.stopPropagation();
          const from = dragFavIdx;
          dragFavIdx = -1;
          endInternalDrag();
          let to = isTop ? myIdx : myIdx + 1;
          if (from < to) to -= 1;
          if (from === to) return;
          const [moved] = ftState.favorites.splice(from, 1);
          ftState.favorites.splice(to, 0, moved);
          renderFolderTree();
          try {
            const res = await api("/api/fs/favorites/reorder", {
              paths: ftState.favorites.map((f) => f.path),
            });
            if (res && res.favorites) {
              ftState.favorites = res.favorites;
              renderFolderTree();
            }
          } catch (err) {
            showToast(err.message || "Không lưu được thứ tự mục Yêu thích.");
          }
          return;
        }
        if (activeDragItems && dragFavIdx < 0) {
          e.preventDefault();
          e.stopPropagation();
          await dropInternalItemsIntoFolder(node.path, { altKey: e.altKey, shiftKey: e.shiftKey });
        }
      });
      row.addEventListener("dragend", () => {
        dragFavIdx = -1;
        endInternalDrag();
        row.classList.remove("fav-dragging", "fav-drag-over-top", "fav-drag-over-bottom");
      });
    } else {
      if (canDragAsFolder) {
        row.draggable = true;
        row.addEventListener("dragstart", (e) => {
          beginInternalDrag(
            [{ path: node.path, name: node.name, isDir: true, isImage: false, ext: "", fileSize: null }],
            "sidebar"
          );
          e.dataTransfer.effectAllowed = "copyMove";
          e.dataTransfer.setData("text/plain", node.path);
        });
        row.addEventListener("dragend", () => endInternalDrag());
      }
      row.addEventListener("dragover", (e) => {
        if (!activeDragItems) return;
        if (activeDragItems.items.some((it) => normFolderPathKey(it.path) === normFolderPathKey(node.path))) return;
        e.preventDefault();
        e.dataTransfer.dropEffect =
          activeDragItems.source === "dropover"
            ? e.shiftKey
              ? "move"
              : "copy"
            : e.altKey
              ? "copy"
              : "move";
        row.classList.add("drop-target-hover");
      });
      row.addEventListener("dragleave", () => row.classList.remove("drop-target-hover"));
      row.addEventListener("drop", async (e) => {
        row.classList.remove("drop-target-hover");
        if (!activeDragItems) return;
        e.preventDefault();
        e.stopPropagation();
        await dropInternalItemsIntoFolder(node.path, { altKey: e.altKey, shiftKey: e.shiftKey });
      });
    }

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
      const badge = document.createElement("span");
      badge.className = "ft-star-badge";
      badge.innerHTML =
        '<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>';
      badge.title = "Thư mục mặc định khi mở ứng dụng";
      row.appendChild(badge);
    }

    row.addEventListener("click", () => {
      activeNavPane = "tree";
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

    // 1. Yêu thích (đưa lên đầu tiên, cho phép thêm nhiều thư mục vào Yêu thích)
    const favHdr = document.createElement("div");
    favHdr.className = "ft-section-header";
    const favTitle = document.createElement("div");
    favTitle.className = "ft-section-title";
    favTitle.textContent = "Yêu thích";
    const favAddBtn = document.createElement("button");
    favAddBtn.type = "button";
    favAddBtn.className = "ft-section-add-btn";
    favAddBtn.textContent = "+";
    favAddBtn.title = "Thêm thư mục vào mục Yêu thích…";
    favAddBtn.onclick = (e) => {
      e.stopPropagation();
      pickAndAddFavoriteFolder();
    };
    favHdr.appendChild(favTitle);
    favHdr.appendChild(favAddBtn);
    el.folderTreeBody.appendChild(favHdr);
    ftState.favorites.forEach((fav, idx) =>
      el.folderTreeBody.appendChild(renderFolderTreeNode(fav, 0, { isFavRoot: true, favIndex: idx }))
    );

    // 2. Đám mây (Google Drive, OneDrive, iCloud Drive, Dropbox)
    if (ftState.cloudDrives.length) {
      const cloudTitle = document.createElement("div");
      cloudTitle.className = "ft-section-title";
      cloudTitle.textContent = "Đám mây";
      el.folderTreeBody.appendChild(cloudTitle);
      ftState.cloudDrives.forEach((cd) => el.folderTreeBody.appendChild(renderFolderTreeNode(cd, 0)));
    }

    // 3. Thiết bị (bao gồm các ổ đĩa trong máy & các ổ đĩa mạng đã map)
    const devTitle = document.createElement("div");
    devTitle.className = "ft-section-title";
    devTitle.textContent = "Thiết bị";
    el.folderTreeBody.appendChild(devTitle);
    ftState.volumes.forEach((vol) => el.folderTreeBody.appendChild(renderFolderTreeNode(vol, 0)));
    ftState.networkDrives.forEach((nd) => el.folderTreeBody.appendChild(renderFolderTreeNode(nd, 0)));

    const connRow = document.createElement("div");
    connRow.className = "ft-row";
    connRow.style.paddingLeft = "6px";
    connRow.style.opacity = "0.78";
    connRow.title = "Kết nối ổ đĩa mạng (SMB / NAS / thư mục chia sẻ LAN)";
    connRow.innerHTML = `<span class="ft-chevron leaf">▸</span>${ftIconSvg("network")}<span class="ft-label">Kết nối máy chủ…</span>`;
    connRow.onclick = () => openConnectNetworkModal();
    el.folderTreeBody.appendChild(connRow);

    // 4. Thùng rác (luôn sẵn sàng để xem và khôi phục ảnh đã xóa)
    const trashSep = document.createElement("div");
    trashSep.className = "ft-trash-sep";
    el.folderTreeBody.appendChild(trashSep);

    const trashNode = ftState.trash || { name: "Thùng rác", path: TRASH_PATH, icon: "trash" };
    const trashRow = document.createElement("div");
    trashRow.className = "ft-row" + (isTrashViewActive() ? " active" : "");
    trashRow.dataset.path = TRASH_PATH;
    trashRow.style.paddingLeft = "6px";
    trashRow.title = "Xem và khôi phục các file ảnh đã xóa trong Thùng rác";
    trashRow.innerHTML = `<span class="ft-chevron leaf">▸</span>${ftIconSvg("trash")}<span class="ft-label">${escapeHtml(trashNode.name || "Thùng rác")}</span>`;
    trashRow.addEventListener("click", () => {
      activeNavPane = "tree";
      browseFolderPath(TRASH_PATH);
    });
    trashRow.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      e.stopPropagation();
      showPopupContextMenu(e.clientX, e.clientY, [
        {
          label: "Mở Thùng rác",
          action: () => browseFolderPath(TRASH_PATH),
        },
        { sep: true },
        {
          label: "Dọn sạch Thùng rác…",
          danger: true,
          action: async () => {
            if (!isTrashViewActive()) await browseFolderPath(TRASH_PATH, { force: true, silent: true });
            await purgeTrashDocs(null, { emptyAll: true });
          },
        },
      ]);
    });
    trashRow.addEventListener("dragover", (e) => {
      if (!activeDragItems || !activeDragItems.items.length || isTrashViewActive()) return;
      e.preventDefault();
      e.stopPropagation();
      trashRow.classList.add("drag-target");
    });
    trashRow.addEventListener("dragleave", () => {
      trashRow.classList.remove("drag-target");
    });
    trashRow.addEventListener("drop", (e) => {
      trashRow.classList.remove("drag-target");
      if (!activeDragItems || !activeDragItems.items.length || isTrashViewActive()) return;
      e.preventDefault();
      e.stopPropagation();
      dropInternalItemsIntoFolder(TRASH_PATH, false);
    });
    el.folderTreeBody.appendChild(trashRow);
  }

  function renderFolderBreadcrumb() {
    const inTrash = isTrashViewActive();
    const folderTitle = inTrash
      ? "Thùng rác"
      : state.currentFolder
        ? state.currentFolder.split(/[\\/]/).filter(Boolean).pop() || state.currentFolder
        : "PicCrop";
    if (el.topbarFolderName) {
      el.topbarFolderName.textContent = folderTitle;
      el.topbarFolderName.title = folderTitle;
    }

    if (el.topbarFolderSub) {
      const qRaw = (state.fsSearch.query || "").trim();
      if (state.mode === "pdf") {
        el.topbarFolderSub.textContent = `${getPdfTargetDocs().length} ảnh ghép`;
      } else if (qRaw) {
        const visCnt = state.documents.filter((d) => matchesSearchQuery(d.name || "", qRaw)).length;
        el.topbarFolderSub.textContent = `Tìm thấy ${visCnt} / ${state.documents.length} ảnh`;
      } else if (state.currentFolder || state.documents.length) {
        el.topbarFolderSub.textContent = `${state.documents.length} ảnh`;
      } else {
        el.topbarFolderSub.textContent = "";
      }
    }

    if (el.trashActionsPill) {
      const showTrashBar = inTrash && state.mode === "edit" && !state.quadCrop.active;
      el.trashActionsPill.classList.toggle("hidden", !showTrashBar);
      const hasTrashSelection = state.documents.length > 0 && (state.viewMode === "single" || state.checkedIds.size > 0 || currentDoc());
      if (el.btnTrashRestore) el.btnTrashRestore.disabled = !hasTrashSelection;
      if (el.btnTrashPurge) el.btnTrashPurge.disabled = !hasTrashSelection;
    }

    if (el.gridZoomPill) {
      const showZoom =
        state.mode === "edit" &&
        state.viewMode === "grid" &&
        !state.quadCrop.active &&
        state.documents.length > 0;
      el.gridZoomPill.classList.toggle("hidden", !showZoom);
      if (el.btnGridZoomOut) el.btnGridZoomOut.disabled = state.gridTileSize <= 105;
      if (el.btnGridZoomIn) el.btnGridZoomIn.disabled = state.gridTileSize >= 360;
    }

    if (el.btnSetDefaultFolder) {
      const hasFolder = !!state.currentFolder && !inTrash;
      const isDef = hasFolder && isDefaultStartupFolder(state.currentFolder);
      el.btnSetDefaultFolder.disabled = !hasFolder;
      el.btnSetDefaultFolder.classList.toggle("star-active", isDef);
      el.btnSetDefaultFolder.title = isDef
        ? "Đang là thư mục mở mặc định (bấm để bỏ)"
        : "Đặt thư mục hiện tại làm thư mục mặc định mỗi khi mở ứng dụng";
    }
  }

  function navigateGridByArrow(key, shiftKey = false) {
    const visibleCards = [...el.photoGrid.querySelectorAll(".photo-card:not(.search-hidden)")];
    if (!visibleCards.length) return;

    const curDoc = currentDoc();
    let curPos = curDoc ? visibleCards.findIndex((c) => c.dataset.docId === curDoc.id) : -1;
    if (curPos < 0 && state.checkedIds.size > 0) {
      curPos = visibleCards.findIndex((c) => state.checkedIds.has(c.dataset.docId));
    }

    let nextPos = curPos;
    if (curPos < 0) {
      nextPos = key === "ArrowLeft" || key === "ArrowUp" ? visibleCards.length - 1 : 0;
    } else if (key === "ArrowLeft") {
      nextPos = Math.max(0, curPos - 1);
    } else if (key === "ArrowRight") {
      nextPos = Math.min(visibleCards.length - 1, curPos + 1);
    } else if (key === "ArrowUp" || key === "ArrowDown") {
      // Nhóm các thẻ theo hàng hiển thị thực tế (tương thích mọi độ rộng cửa sổ & mức zoom lưới)
      const items = visibleCards.map((card, pos) => {
        const r = card.getBoundingClientRect();
        return { pos, top: r.top, cx: (r.left + r.right) / 2 };
      });
      const rows = [];
      items.forEach((it) => {
        const lastRow = rows[rows.length - 1];
        if (!lastRow || Math.abs(it.top - lastRow.top) > 16) {
          rows.push({ top: it.top, items: [it] });
        } else {
          lastRow.items.push(it);
        }
      });
      let curRowIdx = -1;
      let curCx = 0;
      for (let r = 0; r < rows.length; r++) {
        const found = rows[r].items.find((it) => it.pos === curPos);
        if (found) {
          curRowIdx = r;
          curCx = found.cx;
          break;
        }
      }
      const targetRowIdx = key === "ArrowUp" ? curRowIdx - 1 : curRowIdx + 1;
      if (targetRowIdx >= 0 && targetRowIdx < rows.length) {
        let best = rows[targetRowIdx].items[0];
        let bestDist = Math.abs(best.cx - curCx);
        for (let i = 1; i < rows[targetRowIdx].items.length; i++) {
          const cand = rows[targetRowIdx].items[i];
          const d = Math.abs(cand.cx - curCx);
          if (d < bestDist) {
            best = cand;
            bestDist = d;
          }
        }
        nextPos = best.pos;
      }
    }

    const targetCard = visibleCards[nextPos];
    if (!targetCard) return;
    const targetDocIdx = parseInt(targetCard.dataset.idx, 10);
    const targetDoc = state.documents[targetDocIdx];
    if (!targetDoc) return;

    if (shiftKey) {
      const anchor = state.lastCheckedIdx >= 0 ? state.lastCheckedIdx : Math.max(0, state.selectedIndex);
      const lo = Math.min(anchor, targetDocIdx);
      const hi = Math.max(anchor, targetDocIdx);
      state.checkedIds.clear();
      for (let i = lo; i <= hi; i++) {
        const d = state.documents[i];
        if (d) state.checkedIds.add(d.id);
      }
    } else {
      state.checkedIds = new Set([targetDoc.id]);
      state.lastCheckedIdx = targetDocIdx;
    }

    if (targetDocIdx !== state.selectedIndex) {
      state.selectedIndex = targetDocIdx;
      renderAll();
      fetch("/api/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ index: targetDocIdx }),
      }).catch(() => {});
    } else {
      renderAll();
    }

    targetCard.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  async function navigateFolderTreeByArrow(key) {
    if (!el.folderTreeBody) return;
    const rows = [...el.folderTreeBody.querySelectorAll(".ft-row[data-path]")];
    if (!rows.length) return;

    const curIdx = rows.findIndex((r) => r.dataset.path === state.currentFolder);

    if (key === "ArrowDown" || key === "ArrowUp") {
      let nextIdx;
      if (curIdx < 0) {
        nextIdx = key === "ArrowDown" ? 0 : rows.length - 1;
      } else {
        nextIdx = Math.max(0, Math.min(rows.length - 1, curIdx + (key === "ArrowDown" ? 1 : -1)));
      }
      const nextRow = rows[nextIdx];
      if (!nextRow) return;
      nextRow.scrollIntoView({ block: "nearest", behavior: "smooth" });
      if (nextRow.dataset.path !== state.currentFolder) {
        activeNavPane = "tree";
        await browseFolderPath(nextRow.dataset.path, { force: false, silent: true });
      }
      return;
    }

    if (curIdx < 0) return;
    const curRow = rows[curIdx];
    const curPath = curRow.dataset.path;
    const hasChildren = curRow.dataset.hasChildren === "1";

    if (key === "ArrowRight") {
      if (hasChildren && !ftState.expanded.has(curPath)) {
        ftState.expanded.add(curPath);
        if (!ftState.childrenCache.has(curPath)) {
          try {
            const res = await api(`/api/fs/children?path=${encodeURIComponent(curPath)}`);
            ftState.childrenCache.set(curPath, res.folders || []);
          } catch {
            ftState.childrenCache.set(curPath, []);
          }
        }
        renderFolderTree();
      } else if (curIdx + 1 < rows.length) {
        const nextRow = rows[curIdx + 1];
        nextRow.scrollIntoView({ block: "nearest", behavior: "smooth" });
        activeNavPane = "tree";
        await browseFolderPath(nextRow.dataset.path, { force: false, silent: true });
      }
      return;
    }

    if (key === "ArrowLeft") {
      if (ftState.expanded.has(curPath)) {
        ftState.expanded.delete(curPath);
        renderFolderTree();
      } else {
        const parentNode = curRow.closest(".ft-children")?.closest(".ft-node");
        const parentRow = parentNode?.querySelector(":scope > .ft-row[data-path]");
        if (parentRow && parentRow.dataset.path) {
          parentRow.scrollIntoView({ block: "nearest", behavior: "smooth" });
          activeNavPane = "tree";
          await browseFolderPath(parentRow.dataset.path, { force: false, silent: true });
        }
      }
    }
  }

  async function revealFolderInTree(targetPath) {
    if (!targetPath || !el.folderTreeBody) return;
    const targetNorm = normFolderPathKey(targetPath);
    if (!targetNorm) return;

    // 1. Tìm nút gốc sâu nhất chứa targetPath trong Yêu thích / Đám mây / Ổ đĩa / Mạng
    const allRoots = [
      ...ftState.favorites,
      ...ftState.cloudDrives,
      ...ftState.volumes,
      ...ftState.networkDrives,
    ];
    let bestRoot = null;
    let bestLen = -1;
    for (const r of allRoots) {
      if (!r || !r.path) continue;
      const rNorm = normFolderPathKey(r.path);
      if (!rNorm) continue;
      const exact = targetNorm === rNorm;
      const prefix =
        rNorm === "/"
          ? targetNorm.startsWith("/")
          : targetNorm.startsWith(rNorm + "/");
      if ((exact || prefix) && rNorm.length > bestLen) {
        bestRoot = r;
        bestLen = rNorm.length;
      }
    }

    // 2. Mở rộng từng cấp từ nút gốc xuống đúng thư mục đích (tự tải thư mục con chưa có trong cache)
    if (bestRoot) {
      const rootNorm = normFolderPathKey(bestRoot.path);
      if (targetNorm !== rootNorm) {
        const relStr =
          rootNorm === "/"
            ? targetNorm.slice(1)
            : targetNorm.slice(rootNorm.length + 1);
        const segments = relStr.split("/").filter(Boolean);
        let curNodePath = bestRoot.path;

        for (let i = 0; i < segments.length; i++) {
          ftState.expanded.add(curNodePath);
          let children = ftState.childrenCache.get(curNodePath);
          if (!children) {
            try {
              const res = await api(`/api/fs/children?path=${encodeURIComponent(curNodePath)}`);
              children = res.folders || [];
              ftState.childrenCache.set(curNodePath, children);
            } catch {
              children = [];
              ftState.childrenCache.set(curNodePath, children);
            }
          }
          const wantSeg = segments[i];
          const nextChild = children.find((c) => {
            const cNorm = normFolderPathKey(c.path);
            const cBase = cNorm.split("/").filter(Boolean).pop() || "";
            return cBase === wantSeg;
          });
          if (!nextChild) break;
          curNodePath = nextChild.path;
          if (normFolderPathKey(curNodePath) === targetNorm) break;
        }
      }
    }

    // 3. Hiển thị lại cây thư mục và cuộn tới đúng dòng thư mục đích kèm hiệu ứng định vị
    if (state.folderSidebarCollapsed && state.mode === "edit") {
      state.folderSidebarCollapsed = false;
      syncFolderSidebarVisibility();
    }
    renderFolderTree();
    requestAnimationFrame(() => {
      const rows = [...el.folderTreeBody.querySelectorAll(".ft-row[data-path]")];
      const matchRow = rows.find((r) => normFolderPathKey(r.dataset.path) === targetNorm);
      if (matchRow) {
        matchRow.scrollIntoView({ block: "center", behavior: "smooth" });
        matchRow.classList.remove("just-revealed");
        void matchRow.offsetWidth;
        matchRow.classList.add("just-revealed");
      }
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

    const reqSeq = ++browseSeq;
    try {
      const data = await api("/api/fs/browse", { path: folderPath }, silent ? "" : "Đang mở thư mục…");
      if (reqSeq !== browseSeq) return;
      hideSingleInfoPopover();
      if (preSingleInspectorVisible !== null) {
        applyInspectorVisibility(preSingleInspectorVisible);
        preSingleInspectorVisible = null;
      }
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
        const nextPath = data.currentFolder || folderPath;
        if (nextPath && !isTrashPath(nextPath)) {
          localStorage.setItem("piccrop_last_folder", nextPath);
        }
      } catch {}
      applyServerState(data, !silent);
      renderFolderTree();
    } catch (err) {
      if (!silent) {
        const emsg = err.message || "Không mở được thư mục.";
        showToast(emsg);
        if (/quyền truy cập|permission/i.test(emsg)) {
          openPermissionsModal();
        }
      }
    }
  }

  async function refreshPermissionsList() {
    if (!el.permissionsList) return;
    try {
      const data = await api("/api/fs/permissions");
      const items = Array.isArray(data.items) ? data.items : [];
      const deniedCount = Number(data.deniedCount || 0);
      if (el.btnPermissions) {
        el.btnPermissions.classList.toggle("perm-has-denied", deniedCount > 0);
        el.btnPermissions.title =
          deniedCount > 0
            ? `Cài đặt quyền truy cập (${deniedCount} mục chưa được cấp quyền)`
            : "Cài đặt quyền truy cập thư mục & ổ đĩa";
      }
      const isMac = (data.platform || state.platform) === "darwin";
      if (el.btnPermOpenFullDisk) {
        el.btnPermOpenFullDisk.classList.toggle("hidden", !isMac);
      }
      if (el.btnPermOpenFilesSettings) {
        el.btnPermOpenFilesSettings.textContent = isMac
          ? "Mở quyền Tệp & Thư mục"
          : "Mở Cài đặt quyền truy cập Windows";
      }
      if (el.permGuideBox) {
        el.permGuideBox.innerHTML = isMac
          ? `Nếu trước đó bạn đã bấm <strong>Từ chối</strong> quyền truy cập trên macOS, hãy vào <strong>Cài đặt hệ thống → Quyền riêng tư &amp; Bảo mật → Tệp &amp; Thư mục</strong> (hoặc <strong>Toàn quyền truy cập ổ đĩa</strong> để mở cả Thùng rác &amp; mọi ổ đĩa gắn ngoài) rồi bật công tắc cho <strong>PicCrop</strong>.`
          : `Nếu ổ đĩa mạng hoặc thư mục bị hạn chế quyền trên Windows, hãy nhấn <strong>Chọn ổ đĩa / thư mục…</strong> để cấp quyền hoặc mở <strong>Cài đặt quyền truy cập Windows</strong>.`;
      }

      const groups = [
        { key: "drive", title: "Ổ đĩa & Thiết bị" },
        { key: "cloud", title: "Đám mây" },
        { key: "folder", title: "Thư mục hệ thống & Thùng rác" },
      ];
      el.permissionsList.innerHTML = "";
      let renderedAny = false;
      groups.forEach((g) => {
        const list = items.filter((it) => it.category === g.key);
        if (!list.length) return;
        renderedAny = true;
        const hdr = document.createElement("div");
        hdr.className = "perm-group-title";
        hdr.textContent = g.title;
        el.permissionsList.appendChild(hdr);

        list.forEach((it) => {
          const row = document.createElement("div");
          row.className = "perm-row" + (it.status === "denied" ? " is-denied" : "");
          const isDenied = it.status === "denied";
          row.innerHTML = `
            ${ftIconSvg(it.icon || "folder")}
            <div class="perm-row-info">
              <div class="perm-row-name">${escapeHtml(it.name)}</div>
              <div class="perm-row-path" title="${escapeHtml(it.path)}">${escapeHtml(it.path)}</div>
            </div>
            <span class="perm-badge ${isDenied ? "denied" : "granted"}">${isDenied ? "Chưa cấp quyền" : "Đã cấp quyền ✓"}</span>
          `;
          if (isDenied) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "perm-grant-btn";
            btn.textContent = "Cấp quyền…";
            btn.onclick = async () => {
              const res = await api("/api/fs/permissions/open-settings", {
                pane: it.settingsPane || "files_and_folders",
              });
              if (res && res.message) showToast(res.message);
            };
            row.appendChild(btn);
          }
          el.permissionsList.appendChild(row);
        });
      });

      if (!renderedAny) {
        el.permissionsList.innerHTML =
          '<div class="perm-guide-box">Chưa phát hiện ổ đĩa hoặc thư mục nào cần kiểm tra.</div>';
      }
    } catch (err) {
      if (el.permissionsList) {
        el.permissionsList.innerHTML = `<div class="perm-guide-box">Không kiểm tra được quyền truy cập: ${escapeHtml(err.message || err)}</div>`;
      }
    }
  }

  async function openPermissionsModal() {
    hideContextMenu();
    if (!el.permissionsModalBackdrop) return;
    el.permissionsModalBackdrop.classList.remove("hidden");
    await refreshPermissionsList();
  }

  function closePermissionsModal() {
    if (el.permissionsModalBackdrop) el.permissionsModalBackdrop.classList.add("hidden");
  }

  async function grantDriveOrFolderPermission() {
    try {
      const res = await api(
        "/api/fs/permissions/grant",
        { openAfterGrant: true },
        "Đang mở hộp thoại chọn ổ đĩa / thư mục…"
      );
      if (res.cancelled) return;
      if (res.message) showToast(res.message);
      if (res.documents) {
        applyServerState(res, false);
        ftState.childrenCache.clear();
        await initFolderTree(false);
      }
      await refreshPermissionsList();
    } catch (err) {
      showToast(err.message || "Không cấp được quyền truy cập.");
    }
  }

  window.__openPermissionsModal = openPermissionsModal;
  window.__saveOverwrite = handleSaveOverwrite;
  window.__saveAs = handleSaveAs;

  async function initFolderTree(autoBrowseIfEmpty = false) {
    try {
      const roots = await api("/api/fs/roots");
      ftState.favorites = roots.favorites || [];
      ftState.cloudDrives = roots.cloudDrives || [];
      ftState.volumes = roots.volumes || [];
      ftState.networkDrives = roots.networkDrives || [];
      if (roots.trash) ftState.trash = roots.trash;
      ftState.home = roots.home || "";
      if (roots.folderColors && typeof roots.folderColors === "object") {
        const nextMap = {};
        Object.entries(roots.folderColors).forEach(([k, v]) => {
          nextMap[normFolderPathKey(k)] = v;
        });
        ftState.folderColors = nextMap;
      }
      if (roots.savedDefaultFolder !== undefined) {
        state.settings.defaultFolder = roots.savedDefaultFolder || null;
        state.settings.defaultFolderLabel = roots.savedDefaultFolderLabel || "";
      }
      renderFolderTree();

      if (autoBrowseIfEmpty && state.documents.length === 0) {
        const savedDefault = roots.savedDefaultFolder || "";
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
          if (state.currentFolder) {
            await revealFolderInTree(state.currentFolder);
          }
        }
      }
    } catch {}
  }

  function bindEvents() {
    setupWinMenuBar();

    // Cây thư mục duyệt ảnh kiểu Finder
    const toggleSidebar = () => {
      state.folderSidebarCollapsed = !state.folderSidebarCollapsed;
      syncFolderSidebarVisibility();
    };
    if (el.btnToggleFolderSidebar) el.btnToggleFolderSidebar.onclick = toggleSidebar;
    if (el.btnShowFolderSidebar) el.btnShowFolderSidebar.onclick = toggleSidebar;
    if (el.btnSingleShowSidebar) el.btnSingleShowSidebar.onclick = toggleSidebar;
    if (el.btnGridZoomOut) {
      el.btnGridZoomOut.onclick = () => setGridTileSize(state.gridTileSize - 32);
    }
    if (el.btnTrashRestore) {
      el.btnTrashRestore.onclick = () => restoreTrashDocs(null, { chooseDest: false });
    }
    if (el.btnTrashPurge) {
      el.btnTrashPurge.onclick = () => purgeTrashDocs(null, { emptyAll: false });
    }
    if (el.btnGridZoomIn) {
      el.btnGridZoomIn.onclick = () => setGridTileSize(state.gridTileSize + 32);
    }
    if (el.folderTreeBody) {
      el.folderTreeBody.addEventListener("mousedown", () => {
        activeNavPane = "tree";
      });
      el.folderTreeBody.addEventListener("focus", () => {
        activeNavPane = "tree";
      });
    }
    if (el.btnCloseNewFolder) el.btnCloseNewFolder.onclick = closeNewFolderModal;
    if (el.btnCancelNewFolder) el.btnCancelNewFolder.onclick = closeNewFolderModal;
    if (el.btnConfirmNewFolder) el.btnConfirmNewFolder.onclick = confirmCreateNewFolder;
    if (el.newFolderModalBackdrop) {
      el.newFolderModalBackdrop.onclick = (e) => {
        if (e.target === el.newFolderModalBackdrop) closeNewFolderModal();
      };
    }
    if (el.inpNewFolder) {
      el.inpNewFolder.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          confirmCreateNewFolder();
        } else if (e.key === "Escape") {
          e.preventDefault();
          closeNewFolderModal();
        }
      });
    }
    if (el.fsSearchInput) {
      el.fsSearchInput.addEventListener("input", (e) => triggerFsSearch(e.target.value));
      el.fsSearchInput.addEventListener("focus", () => {
        if ((state.fsSearch.query || "").trim()) renderFsSearchPopover();
      });
      el.fsSearchInput.addEventListener("keydown", (e) => {
        const popOpen = el.fsSearchPopover && !el.fsSearchPopover.classList.contains("hidden");
        const rows = popOpen ? [...el.fsSearchPopover.querySelectorAll(".ft-search-row")] : [];
        if (e.key === "ArrowDown" && rows.length) {
          e.preventDefault();
          searchPopoverActiveIdx = (searchPopoverActiveIdx + 1) % rows.length;
          updateSearchPopoverHighlight();
        } else if (e.key === "ArrowUp" && rows.length) {
          e.preventDefault();
          searchPopoverActiveIdx = searchPopoverActiveIdx <= 0 ? rows.length - 1 : searchPopoverActiveIdx - 1;
          updateSearchPopoverHighlight();
        } else if (e.key === "Enter" && rows.length) {
          e.preventDefault();
          const target = rows[searchPopoverActiveIdx >= 0 ? searchPopoverActiveIdx : 0];
          if (target) target.click();
        } else if (e.key === "Escape") {
          e.preventDefault();
          if (popOpen) {
            hideFsSearchPopover();
          } else if (state.fsSearch.query) {
            clearFsSearch();
          } else {
            el.fsSearchInput.blur();
          }
        }
      });
    }
    if (el.btnClearFsSearch) {
      el.btnClearFsSearch.onclick = () => {
        clearFsSearch();
        el.fsSearchInput?.focus();
      };
    }

    // Hỗ trợ ⌘C / ⌘X / ⌘V từ thanh menu macOS (WKWebView bắn DOM copy/cut/paste event)
    document.addEventListener("copy", (e) => {
      const tag = document.activeElement?.tagName?.toUpperCase() || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      const selTxt = window.getSelection?.()?.toString?.() || "";
      if (selTxt) return;
      if (state.mode === "edit" && state.documents.length && !state.quadCrop.active) {
        e.preventDefault();
        copyOrCutSelectedImages("copy");
      }
    });
    document.addEventListener("cut", (e) => {
      const tag = document.activeElement?.tagName?.toUpperCase() || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      const selTxt = window.getSelection?.()?.toString?.() || "";
      if (selTxt) return;
      if (state.mode === "edit" && state.documents.length && !state.quadCrop.active) {
        e.preventDefault();
        copyOrCutSelectedImages("cut");
      }
    });
    document.addEventListener("paste", (e) => {
      const tag = document.activeElement?.tagName?.toUpperCase() || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (state.mode === "edit" && !state.quadCrop.active && canPasteIntoCurrentFolder()) {
        e.preventDefault();
        pasteImagesToFolder();
      }
    });

    if (el.btnRefreshFolder) {
      el.btnRefreshFolder.onclick = async () => {
        ftState.childrenCache.clear();
        await initFolderTree(false);
        if (state.currentFolder) {
          browseFolderPath(state.currentFolder, { force: false });
        }
      };
    }
    if (el.btnSetDefaultFolder) {
      el.btnSetDefaultFolder.onclick = () => {
        if (!state.currentFolder) return;
        if (isDefaultStartupFolder(state.currentFolder)) {
          setDefaultStartupFolder("", "");
        } else {
          const lbl = state.currentFolder.split(/[\\/]/).filter(Boolean).pop() || state.currentFolder;
          setDefaultStartupFolder(state.currentFolder, lbl);
        }
      };
    }

    // Đóng menu chuột phải, popover tìm kiếm & popover thông tin ảnh khi click ra ngoài
    window.addEventListener("mousedown", (e) => {
      if (!el.imgContextMenu.classList.contains("hidden") && !e.target.closest("#imgContextMenu")) {
        hideContextMenu();
      }
      if (
        el.fsSearchPopover &&
        !el.fsSearchPopover.classList.contains("hidden") &&
        !e.target.closest("#topbarSearchWrap")
      ) {
        hideFsSearchPopover();
      }
      if (
        el.singleInfoPopover &&
        !el.singleInfoPopover.classList.contains("hidden") &&
        !e.target.closest("#singleInfoPopover") &&
        !e.target.closest("#btnSingleInfo")
      ) {
        hideSingleInfoPopover();
      }
    });

    if (el.btnShareTopbar) {
      el.btnShareTopbar.onclick = () => shareSelectedImages(el.btnShareTopbar);
    }
    if (el.btnCloseWinShare) el.btnCloseWinShare.onclick = closeWinShareModal;
    if (el.btnCancelWinShare) el.btnCancelWinShare.onclick = closeWinShareModal;
    if (el.winShareModalBackdrop) {
      el.winShareModalBackdrop.onclick = (e) => {
        if (e.target === el.winShareModalBackdrop) closeWinShareModal();
      };
    }
    if (el.btnWinShareCopy) {
      el.btnWinShareCopy.onclick = async () => {
        const paths = [...pendingWinSharePaths];
        closeWinShareModal();
        try {
          const res = await api("/api/share-files", { action: "copy_clipboard", paths });
          showToast(res.message || "Đã sao chép file ảnh để gửi.");
        } catch (err) {
          showToast(err.message || "Không thể sao chép file ảnh.");
        }
      };
    }
    if (el.btnWinShareReveal) {
      el.btnWinShareReveal.onclick = async () => {
        const paths = [...pendingWinSharePaths];
        closeWinShareModal();
        try {
          const res = await api("/api/share-files", { action: "reveal", paths });
          showToast(res.message || "Đã mở thư mục chứa file ảnh.");
        } catch (err) {
          showToast(err.message || "Không mở được thư mục.");
        }
      };
    }
    if (el.btnWinShareOpenWith) {
      el.btnWinShareOpenWith.onclick = async () => {
        const paths = [...pendingWinSharePaths];
        closeWinShareModal();
        try {
          const res = await api("/api/share-files", { action: "open_with", paths });
          showToast(res.message || "Đã mở danh sách ứng dụng để chia sẻ.");
        } catch (err) {
          showToast(err.message || "Không mở được hộp thoại chọn ứng dụng.");
        }
      };
    }

    if (el.btnCloseConflict) el.btnCloseConflict.onclick = () => closeConflictModal(null);
    if (el.btnCancelConflict) el.btnCancelConflict.onclick = () => closeConflictModal(null);
    if (el.conflictModalBackdrop) {
      el.conflictModalBackdrop.onclick = (e) => {
        if (e.target === el.conflictModalBackdrop) closeConflictModal(null);
      };
    }
    if (el.btnConflictKeepBoth) el.btnConflictKeepBoth.onclick = () => closeConflictModal("keep_both");
    if (el.btnConflictMerge) el.btnConflictMerge.onclick = () => closeConflictModal("merge");
    if (el.btnConflictOverwrite) el.btnConflictOverwrite.onclick = () => closeConflictModal("overwrite");
    if (el.btnConflictSkip) el.btnConflictSkip.onclick = () => closeConflictModal("skip");

    el.btnToggleInspector.onclick = () => {
      if (state.mode === "pdf") {
        applyInspectorVisibility(true);
        showToast("Thanh công cụ luôn hiển thị ở chế độ Ghép ảnh.");
        return;
      }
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

    const dragRegions = [document.querySelector(".topbar"), el.sidebarTopBar].filter(Boolean);
    dragRegions.forEach((region) => {
      region.addEventListener("mousedown", (e) => {
        if (e.button !== 0) return;
        if (e.target.closest("button, input, select, .segmented, .title-pill, .topbar-search-wrap, .grid-zoom-pill")) return;
        if (window.webkit?.messageHandlers?.nativeBridge) {
          window.webkit.messageHandlers.nativeBridge.postMessage({ action: "startDrag" });
        }
      });
      region.addEventListener("dblclick", (e) => {
        if (e.target.closest("button, input, select, .segmented, .title-pill, .topbar-search-wrap, .grid-zoom-pill")) return;
        if (window.webkit?.messageHandlers?.nativeBridge) {
          window.webkit.messageHandlers.nativeBridge.postMessage({ action: "toggleZoom" });
        }
      });
    });

    el.btnEmptyOpen.onclick = () => openFilesDialog(true);
    el.btnClearChecks.onclick = clearAllGridChecks;

    // Cho phép thanh menu macOS gọi trực tiếp mở/thêm ảnh & Print
    window.__openFiles = (replace) => openFilesDialog(!!replace);
    window.__openExportPdf = () => {
      if (!state.documents.length) return;
      if (state.mode !== "pdf") {
        switchMode("pdf");
      }
      openPrintToModal();
    };

    // Thanh trạng thái chỉ hiển thị tên file, kích thước file và kích cỡ ảnh (không sao chép đường dẫn)

    if (el.btnExitPdfMode) {
      el.btnExitPdfMode.onclick = () => switchMode("edit");
    }

    el.btnUndo.onclick = () => handleUndoAction();
    el.btnRedo.onclick = () => handleRedoAction();
    el.btnExportPdf.onclick = openPrintToModal;

    // Hộp thoại Cài đặt quyền truy cập thư mục & ổ đĩa
    if (el.btnPermissions) el.btnPermissions.onclick = () => openPermissionsModal();
    if (el.btnClosePermissions) el.btnClosePermissions.onclick = closePermissionsModal;
    if (el.btnDonePermissions) el.btnDonePermissions.onclick = closePermissionsModal;
    if (el.permissionsModalBackdrop) {
      el.permissionsModalBackdrop.onclick = (e) => {
        if (e.target === el.permissionsModalBackdrop) closePermissionsModal();
      };
    }
    if (el.btnPermRefresh) el.btnPermRefresh.onclick = () => refreshPermissionsList();
    if (el.btnPermOpenFilesSettings) {
      el.btnPermOpenFilesSettings.onclick = async () => {
        const res = await api("/api/fs/permissions/open-settings", { pane: "files_and_folders" });
        if (res && res.message) showToast(res.message);
      };
    }
    if (el.btnPermOpenFullDisk) {
      el.btnPermOpenFullDisk.onclick = async () => {
        const res = await api("/api/fs/permissions/open-settings", { pane: "full_disk_access" });
        if (res && res.message) showToast(res.message);
      };
    }
    if (el.btnPermGrantPick) {
      el.btnPermGrantPick.onclick = () => grantDriveOrFolderPermission();
    }

    // Hộp thoại Print (In trực tiếp ra máy in hoặc Lưu dưới dạng PDF)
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
      stepPdfPreviewPage(-1, "x");
    };
    el.btnPdfNextPage.onclick = () => {
      stepPdfPreviewPage(1, "x");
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
    el.rngMargin.onchange = () => refreshPdfPreview();
    el.rngSpacing.oninput = () => {
      state.pdf.spacingMm = parseFloat(el.rngSpacing.value);
      el.valSpacing.textContent = `${state.pdf.spacingMm} mm`;
    };
    el.rngSpacing.onchange = () => refreshPdfPreview();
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

      if (!el.aboutModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape" || e.key === "Enter") {
          e.preventDefault();
          closeAboutModal();
        }
        return;
      }

      if (el.permissionsModalBackdrop && !el.permissionsModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closePermissionsModal();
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

      if (el.newFolderModalBackdrop && !el.newFolderModalBackdrop.classList.contains("hidden")) {
        return;
      }

      if (el.winShareModalBackdrop && !el.winShareModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closeWinShareModal();
        }
        return;
      }

      if (el.conflictModalBackdrop && !el.conflictModalBackdrop.classList.contains("hidden")) {
        if (e.key === "Escape") {
          e.preventDefault();
          closeConflictModal(null);
        }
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
      } else if (mod && keyLow === "f") {
        e.preventDefault();
        focusFsSearch();
      } else if (mod && keyLow === "c" && !inInput && state.mode === "edit" && !state.quadCrop.active && state.documents.length) {
        const selTxt = window.getSelection?.()?.toString?.() || "";
        if (!selTxt) {
          e.preventDefault();
          copyOrCutSelectedImages("copy");
        }
      } else if (mod && keyLow === "x" && !inInput && state.mode === "edit" && !state.quadCrop.active && state.documents.length) {
        const selTxt = window.getSelection?.()?.toString?.() || "";
        if (!selTxt) {
          e.preventDefault();
          copyOrCutSelectedImages("cut");
        }
      } else if (mod && keyLow === "v" && !inInput && state.mode === "edit" && !state.quadCrop.active && canPasteIntoCurrentFolder()) {
        e.preventDefault();
        pasteImagesToFolder();
      } else if (e.key === "F2" && !inInput && currentDoc() && !state.quadCrop.active) {
        e.preventDefault();
        openRenameModal(currentDoc());
      } else if (mod && keyLow === "a" && !inInput && isDropoverExpanded() && state.dropover.items.length) {
        e.preventDefault();
        selectAllDropoverItems();
      } else if (mod && keyLow === "a" && !inInput && state.mode === "edit" && state.viewMode === "grid" && state.documents.length) {
        e.preventDefault();
        selectAllGridChecks();
      } else if (mod && e.shiftKey && keyLow === "s") {
        e.preventDefault();
        if (getSaveTargetDocs().length) handleSaveAs();
      } else if (mod && keyLow === "s") {
        e.preventDefault();
        if (getSaveTargetDocs().length) handleSaveOverwrite();
      } else if (mod && e.shiftKey && keyLow === "z" && !inInput) {
        e.preventDefault();
        if (!el.btnRedo.disabled) handleRedoAction();
      } else if (mod && keyLow === "z" && !inInput) {
        e.preventDefault();
        if (!el.btnUndo.disabled) handleUndoAction();
      } else if (mod && keyLow === "y" && !inInput) {
        e.preventDefault();
        if (!el.btnRedo.disabled) handleRedoAction();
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
      } else if (mod && e.key === "," && !inInput) {
        e.preventDefault();
        openPermissionsModal();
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
      } else if (e.key === "Escape" && state.mode === "pdf") {
        e.preventDefault();
        switchMode("edit");
      } else if (e.key === "Escape" && state.mode === "edit" && state.viewMode === "single") {
        e.preventDefault();
        exitSingleView();
      } else if (e.key === "Escape" && isDropoverExpanded() && state.dropover.selectedPaths.size > 0) {
        e.preventDefault();
        clearDropoverSelection();
      } else if (e.key === "Escape" && state.mode === "edit" && state.viewMode === "grid" && state.checkedIds.size > 0) {
        e.preventDefault();
        clearAllGridChecks();
      } else if (e.key === "Enter" && state.mode === "edit" && state.viewMode === "grid" && currentDoc()) {
        if (!inInput && tag !== "BUTTON") {
          e.preventDefault();
          if (activeNavPane === "tree") {
            activeNavPane = "grid";
            const cur = currentDoc();
            if (cur) {
              const card = el.photoGrid.querySelector(`.photo-card[data-doc-id="${CSS.escape(cur.id)}"]`);
              if (card) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
            }
          } else {
            enterSingleView();
          }
        }
      } else if (
        (e.key === "ArrowLeft" || e.key === "ArrowRight" || e.key === "ArrowUp" || e.key === "ArrowDown" || e.key === "PageUp" || e.key === "PageDown") &&
        state.mode === "pdf" &&
        !inInput
      ) {
        e.preventDefault();
        const isVert = e.key === "ArrowUp" || e.key === "ArrowDown" || e.key === "PageUp" || e.key === "PageDown";
        const dir = e.key === "ArrowLeft" || e.key === "ArrowUp" || e.key === "PageUp" ? -1 : 1;
        stepPdfPreviewPage(dir, isVert ? "y" : "x");
      } else if (
        (e.key === "ArrowLeft" || e.key === "ArrowRight" || e.key === "ArrowUp" || e.key === "ArrowDown") &&
        state.mode === "edit" &&
        !state.quadCrop.active &&
        !inInput
      ) {
        e.preventDefault();
        if (state.viewMode === "single") {
          stepSelectedImage(e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1, true);
        } else if (activeNavPane === "tree") {
          navigateFolderTreeByArrow(e.key);
        } else {
          navigateGridByArrow(e.key, e.shiftKey);
        }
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
    const show = state.mode === "pdf" ? true : !!visible;
    el.rightInspector.classList.toggle("collapsed", !show);
    el.btnToggleInspector.classList.toggle("active", show);
    syncSingleEditButton();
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
    setupFolderSidebarResizer();
    setupDropoverShelf();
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
      const savedWidth = data.settings?.folderSidebarWidth;
      if (savedWidth) {
        applyFolderSidebarWidth(savedWidth);
      } else {
        try {
          const localW = parseInt(localStorage.getItem("piccrop_folder_sidebar_w") || "", 10);
          if (localW >= 170 && localW <= 480) applyFolderSidebarWidth(localW);
        } catch {}
      }
      try {
        const savedTile = parseInt(localStorage.getItem("piccrop_grid_tile") || "", 10);
        if (savedTile >= 105 && savedTile <= 360) setGridTileSize(savedTile);
      } catch {}
      const showInspector = data.settings?.inspectorVisibleOnOpen !== false;
      applyInspectorVisibility(showInspector);
      syncStartupPrefsToNative(showInspector);
      await initFolderTree(!(data.documents && data.documents.length));
    } catch (_) {}
  }

  init();
})();
