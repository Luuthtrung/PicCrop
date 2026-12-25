import AppKit
import CoreServices
import Foundation
import PDFKit
import Photos
import UniformTypeIdentifiers
import WebKit

/// Native macOS 27 AppKit + WKWebView Desktop Host for SmartDoc Studio.
/// Provides real macOS traffic lights integrated into the toolbar, true NSVisualEffectView
/// vibrancy, native macOS Menu Bar (File / Chỉnh sửa / Hiển thị / Cửa sổ), custom Dock icon,
/// and native JS <-> AppKit bridge (appearance sync, window dragging).
final class SmartDocWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

final class NativeWebView: WKWebView {
    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        // Loại bỏ menu ngữ cảnh trình duyệt (Reload / Back / Inspect) để cảm giác 100% native
        menu.items.removeAll { item in
            let id = item.identifier?.rawValue ?? ""
            return id.contains("Reload")
                || id.contains("GoBack")
                || id.contains("GoForward")
                || id.contains("Inspect")
                || id.contains("OpenLink")
                || id.contains("Download")
        }
        super.willOpenMenu(menu, with: event)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate {
    private var targetURL: URL?
    private var backendProcess: Process?
    private var window: NSWindow!
    private var visualEffect: NSVisualEffectView!
    private var webView: NativeWebView!
    private var allowImmediateQuit = false
    private var quitPromptActive = false
    private var pendingTerminateReply = false
    private var webViewReady = false
    private var pendingOpenPaths: [String] = []
    private var activePrintDoc: PDFDocument?
    private var activePrintTempPath: String?
    private var inspectorStartupMenuItem: NSMenuItem?

    init(url: URL?) {
        self.targetURL = url
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.applicationIconImage = makeAppIcon()

        buildMainMenu()

        if targetURL == nil {
            do {
                targetURL = try startBundledBackend()
            } catch {
                let alert = NSAlert()
                alert.alertStyle = .critical
                alert.messageText = "Không thể khởi chạy PicCrop"
                alert.informativeText = error.localizedDescription
                alert.addButton(withTitle: "Đóng")
                alert.runModal()
                allowImmediateQuit = true
                NSApp.terminate(nil)
                return
            }
        }

        buildMainWindow()
        NSApp.activate(ignoringOtherApps: true)
    }

    private func startBundledBackend() throws -> URL {
        guard let resURL = Bundle.main.resourceURL else {
            throw NSError(domain: "PicCrop", code: 1, userInfo: [NSLocalizedDescriptionKey: "Không tìm thấy thư mục Resources của ứng dụng."])
        }
        let pythonHome = resURL.appendingPathComponent("python")
        let pythonBin = pythonHome.appendingPathComponent("bin/python3")
        let appDir = resURL.appendingPathComponent("app")
        let runnerScript = appDir.appendingPathComponent("run_backend.py")

        guard FileManager.default.isExecutableFile(atPath: pythonBin.path),
              FileManager.default.fileExists(atPath: runnerScript.path) else {
            throw NSError(
                domain: "PicCrop",
                code: 2,
                userInfo: [NSLocalizedDescriptionKey: "Thiếu thành phần thực thi nội bộ trong gói PicCrop.app."]
            )
        }

        let proc = Process()
        proc.executableURL = pythonBin
        proc.arguments = ["-u", runnerScript.path]
        proc.currentDirectoryURL = appDir

        var env = ProcessInfo.processInfo.environment
        env["PYTHONHOME"] = pythonHome.path
        env["PYTHONPATH"] = appDir.path
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONUTF8"] = "1"
        env["OMP_NUM_THREADS"] = "2"
        env["OPENBLAS_NUM_THREADS"] = "1"
        env["VECLIB_MAXIMUM_THREADS"] = "2"
        proc.environment = env

        let outPipe = Pipe()
        let errPipe = Pipe()
        proc.standardOutput = outPipe
        proc.standardError = errPipe

        try proc.run()
        self.backendProcess = proc

        let readHandle = outPipe.fileHandleForReading
        var buffer = Data()
        let deadline = Date().addingTimeInterval(20.0)

        while Date() < deadline {
            let chunk = readHandle.availableData
            if chunk.isEmpty {
                break
            }
            buffer.append(chunk)
            if let text = String(data: buffer, encoding: .utf8) {
                for line in text.split(separator: "\n") {
                    if line.hasPrefix("PICCROP_URL=") {
                        let urlStr = String(line.dropFirst("PICCROP_URL=".count)).trimmingCharacters(in: .whitespacesAndNewlines)
                        if let u = URL(string: urlStr) {
                            // Tiếp tục xả stdout/stderr ở nền để tiến trình con không bị đầy buffer
                            readHandle.readabilityHandler = { h in _ = h.availableData }
                            errPipe.fileHandleForReading.readabilityHandler = { h in _ = h.availableData }
                            return u
                        }
                    }
                }
            }
        }

        let errData = errPipe.fileHandleForReading.readDataToEndOfFile()
        let errText = String(data: errData, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        proc.terminate()
        self.backendProcess = nil
        throw NSError(
            domain: "PicCrop",
            code: 3,
            userInfo: [
                NSLocalizedDescriptionKey: errText.isEmpty
                    ? "Máy chủ xử lý ảnh nội bộ không phản hồi."
                    : "Lỗi khởi chạy máy chủ xử lý ảnh:\n\(errText)"
            ]
        )
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if allowImmediateQuit {
            return true
        }
        promptBeforeQuit(fromAppTerminate: false)
        return false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if allowImmediateQuit {
            return .terminateNow
        }
        if quitPromptActive {
            pendingTerminateReply = true
            return .terminateLater
        }
        promptBeforeQuit(fromAppTerminate: true)
        return .terminateLater
    }

    private func apiURL(path: String) -> URL? {
        guard let base = targetURL, var comps = URLComponents(url: base, resolvingAgainstBaseURL: false) else { return nil }
        comps.path = path
        return comps.url
    }

    private func fetchDirtySummary(completion: @escaping (Int, [String]) -> Void) {
        guard let stateURL = apiURL(path: "/api/state") else {
            completion(0, [])
            return
        }
        var req = URLRequest(url: stateURL)
        req.timeoutInterval = 1.2
        URLSession.shared.dataTask(with: req) { data, _, _ in
            var dirtyNames: [String] = []
            if let data = data,
               let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let docs = json["documents"] as? [[String: Any]] {
                for doc in docs {
                    if let dirty = doc["dirty"] as? Bool, dirty {
                        dirtyNames.append((doc["name"] as? String) ?? "Ảnh")
                    }
                }
            }
            DispatchQueue.main.async {
                completion(dirtyNames.count, dirtyNames)
            }
        }.resume()
    }

    private func saveDirtyDocuments(completion: @escaping (Bool, String?) -> Void) {
        guard let saveURL = apiURL(path: "/api/save-dirty") else {
            completion(false, "Không kết nối được máy chủ cục bộ.")
            return
        }
        var req = URLRequest(url: saveURL)
        req.httpMethod = "POST"
        req.httpBody = Data("{}".utf8)
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.timeoutInterval = 120.0
        URLSession.shared.dataTask(with: req) { data, response, err in
            DispatchQueue.main.async {
                if let err = err {
                    completion(false, err.localizedDescription)
                    return
                }
                if let http = response as? HTTPURLResponse, http.statusCode != 200 {
                    completion(false, "Không thể lưu các thay đổi (HTTP \(http.statusCode)).")
                    return
                }
                if let data = data,
                   let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                    if let cancelled = json["cancelled"] as? Bool, cancelled {
                        completion(false, nil)
                        return
                    }
                    if let errMsg = json["error"] as? String, !errMsg.isEmpty {
                        completion(false, errMsg)
                        return
                    }
                }
                completion(true, nil)
            }
        }.resume()
    }

    private func promptBeforeQuit(fromAppTerminate: Bool) {
        if quitPromptActive {
            if fromAppTerminate {
                pendingTerminateReply = true
            }
            return
        }
        quitPromptActive = true
        if fromAppTerminate {
            pendingTerminateReply = true
        }

        fetchDirtySummary { [weak self] dirtyCount, dirtyNames in
            guard let self = self else { return }
            NSApp.activate(ignoringOtherApps: true)
            self.window.makeKeyAndOrderFront(nil)

            let alert = NSAlert()
            if dirtyCount > 0 {
                alert.alertStyle = .warning
                alert.messageText = "Lưu thay đổi trước khi thoát?"
                let preview = dirtyNames.prefix(3).joined(separator: ", ")
                let suffix = dirtyNames.count > 3 ? " và \(dirtyNames.count - 3) ảnh khác" : ""
                alert.informativeText = "Có \(dirtyCount) ảnh đã chỉnh sửa nhưng chưa được lưu (\(preview)\(suffix)). Bạn có muốn lưu lại các thay đổi này trước khi thoát PicCrop không?"

                let btnSave = alert.addButton(withTitle: "Lưu & Thoát")
                btnSave.keyEquivalent = "\r"

                let btnDiscard = alert.addButton(withTitle: "Thoát không lưu")
                btnDiscard.hasDestructiveAction = true

                let btnCancel = alert.addButton(withTitle: "Hủy")
                btnCancel.keyEquivalent = "\u{1b}"

                alert.beginSheetModal(for: self.window) { [weak self] resp in
                    guard let self = self else { return }
                    switch resp {
                    case .alertFirstButtonReturn:
                        self.triggerJS("window.__setQuitSavingBusy?.(true);")
                        self.saveDirtyDocuments { ok, errMsg in
                            self.triggerJS("window.__setQuitSavingBusy?.(false);")
                            if ok {
                                self.finishQuitDecision(shouldQuit: true)
                            } else {
                                if let errMsg = errMsg {
                                    let errAlert = NSAlert()
                                    errAlert.alertStyle = .critical
                                    errAlert.messageText = "Chưa thể lưu thay đổi"
                                    errAlert.informativeText = errMsg
                                    errAlert.addButton(withTitle: "Đóng")
                                    errAlert.beginSheetModal(for: self.window) { _ in
                                        self.finishQuitDecision(shouldQuit: false)
                                    }
                                } else {
                                    self.finishQuitDecision(shouldQuit: false)
                                }
                            }
                        }
                    case .alertSecondButtonReturn:
                        self.finishQuitDecision(shouldQuit: true)
                    default:
                        self.finishQuitDecision(shouldQuit: false)
                    }
                }
            } else {
                alert.alertStyle = .informational
                alert.messageText = "Bạn có muốn thoát PicCrop?"
                alert.informativeText = "Bạn có chắc chắn muốn đóng ứng dụng không?"

                let btnQuit = alert.addButton(withTitle: "Thoát")
                btnQuit.keyEquivalent = "\r"

                let btnCancel = alert.addButton(withTitle: "Hủy")
                btnCancel.keyEquivalent = "\u{1b}"

                alert.beginSheetModal(for: self.window) { [weak self] resp in
                    guard let self = self else { return }
                    self.finishQuitDecision(shouldQuit: resp == .alertFirstButtonReturn)
                }
            }
        }
    }

    private func finishQuitDecision(shouldQuit: Bool) {
        quitPromptActive = false
        if shouldQuit {
            allowImmediateQuit = true
            if pendingTerminateReply {
                pendingTerminateReply = false
                NSApp.reply(toApplicationShouldTerminate: true)
            } else {
                window.close()
            }
        } else {
            if pendingTerminateReply {
                pendingTerminateReply = false
                NSApp.reply(toApplicationShouldTerminate: false)
            }
            window.makeKeyAndOrderFront(nil)
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        // Gửi tín hiệu tắt sạch máy chủ Python cục bộ ngay khi đóng ứng dụng
        if let shutdownURL = apiURL(path: "/api/shutdown") {
            var req = URLRequest(url: shutdownURL)
            req.httpMethod = "POST"
            req.httpBody = Data("{}".utf8)
            req.timeoutInterval = 1.0
            let sem = DispatchSemaphore(value: 0)
            URLSession.shared.dataTask(with: req) { _, _, _ in sem.signal() }.resume()
            _ = sem.wait(timeout: .now() + 0.8)
        }
        if let proc = backendProcess, proc.isRunning {
            proc.terminate()
            let limit = Date().addingTimeInterval(0.8)
            while proc.isRunning && Date() < limit {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if proc.isRunning {
                kill(proc.processIdentifier, SIGKILL)
            }
        }
    }

    private func buildMainWindow() {
        let frame = NSRect(x: 0, y: 0, width: 1360, height: 860)
        let style: NSWindow.StyleMask = [
            .titled,
            .closable,
            .miniaturizable,
            .resizable,
            .fullSizeContentView,
        ]

        window = SmartDocWindow(contentRect: frame, styleMask: style, backing: .buffered, defer: false)
        window.title = "PicCrop"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isOpaque = false
        window.backgroundColor = .clear
        window.minSize = NSSize(width: 980, height: 640)
        window.toolbarStyle = .unified
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()

        // Nền kính mờ native thực sự của macOS (NSVisualEffectView)
        visualEffect = NSVisualEffectView(frame: frame)
        visualEffect.autoresizingMask = [.width, .height]
        visualEffect.blendingMode = .behindWindow
        visualEffect.material = .underWindowBackground
        visualEffect.state = .active

        // Cấu hình WKWebView trong suốt + bộ đệm không lưu đĩa để tiết kiệm RAM tối đa
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.add(self, name: "nativeBridge")
        config.preferences.setValue(false, forKey: "developerExtrasEnabled")

        // Đánh dấu chế độ native macOS ngay trước khi CSS/JS chạy
        let nativeScript = WKUserScript(
            source: "document.documentElement.classList.add('native-macos'); window.__SMARTDOC_NATIVE__ = true;",
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        )
        config.userContentController.addUserScript(nativeScript)

        webView = NativeWebView(frame: frame, configuration: config)
        webView.autoresizingMask = [.width, .height]
        webView.setValue(false, forKey: "drawsBackground")
        webView.allowsBackForwardNavigationGestures = false
        webView.allowsMagnification = false
        webView.navigationDelegate = self

        visualEffect.addSubview(webView)
        window.contentView = visualEffect

        // Đồng bộ giao diện ban đầu với chế độ Sáng/Tối hiện tại của macOS
        syncInitialAppearance()

        if let url = targetURL {
            let req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData)
            webView.load(req)
        }
        window.makeKeyAndOrderFront(nil)
    }

    private func syncInitialAppearance() {
        let isDark = NSApp.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        window.appearance = NSAppearance(named: isDark ? .darkAqua : .aqua)
    }

    // MARK: - Native JS Bridge (Theme Sync & Window Drag)

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let action = body["action"] as? String else { return }

        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            switch action {
            case "setTheme":
                let theme = (body["theme"] as? String) ?? "light"
                self.window.appearance = NSAppearance(named: theme == "dark" ? .darkAqua : .aqua)
            case "syncStartupPrefs":
                if let showInspector = body["inspectorVisibleOnOpen"] as? Bool {
                    self.inspectorStartupMenuItem?.state = showInspector ? .on : .off
                }
            case "startDrag":
                if let event = NSApp.currentEvent {
                    self.window.performDrag(with: event)
                }
            case "toggleZoom":
                self.window.performZoom(nil)
            case "openFiles":
                let replace = (body["replace"] as? Bool) ?? true
                self.presentNativeOpenPanel(replace: replace)
            case "savePdfDialog":
                let defaultName = (body["defaultName"] as? String) ?? "PicCrop.pdf"
                let initialDir = body["initialDir"] as? String
                self.presentNativeSavePdfPanel(defaultName: defaultName, initialDir: initialDir)
            case "printPdf":
                if let pdfPath = body["pdfPath"] as? String, !pdfPath.isEmpty {
                    let pageSize = (body["pageSize"] as? String) ?? "A4"
                    let orientation = (body["orientation"] as? String) ?? "portrait"
                    self.presentNativePrintPdf(pdfPath: pdfPath, pageSize: pageSize, orientation: orientation)
                }
            case "applePhotosRequestAlbums":
                self.applePhotosRequestAlbums()
            case "applePhotosFetchAssets":
                let albumId = (body["albumId"] as? String) ?? "all"
                let offset = (body["offset"] as? Int) ?? 0
                let limit = (body["limit"] as? Int) ?? 60
                self.applePhotosFetchAssets(albumId: albumId, offset: offset, limit: limit)
            case "applePhotosImportAssets":
                let assetIds = (body["assetIds"] as? [String]) ?? []
                let replace = (body["replace"] as? Bool) ?? false
                self.applePhotosImportAssets(assetIds: assetIds, replace: replace)
            case "applePhotosHydrateAssets":
                let reqItems = (body["items"] as? [[String: Any]]) ?? []
                self.applePhotosHydrateAssets(items: reqItems)
            case "applePhotosSaveImages":
                let paths = (body["paths"] as? [String]) ?? []
                self.applePhotosSaveImages(paths: paths)
            case "applePhotosToggleFavorite":
                if let assetId = body["assetId"] as? String {
                    let fav = (body["isFavorite"] as? Bool) ?? true
                    self.applePhotosToggleFavorite(assetId: assetId, isFavorite: fav)
                }
            case "applePhotosDeleteAssets":
                let assetIds = (body["assetIds"] as? [String]) ?? []
                self.applePhotosDeleteAssets(assetIds: assetIds)
            default:
                break
            }
        }
    }

    private func presentNativeOpenPanel(replace: Bool) {
        let panel = NSOpenPanel()
        panel.title = replace ? "Mở ảnh" : "Thêm ảnh"
        panel.message = "Nhấn ⌘A để chọn tất cả hình ảnh trong thư mục hiện tại"
        panel.prompt = replace ? "Mở ảnh" : "Thêm ảnh"
        panel.allowsMultipleSelection = true
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowedContentTypes = [.image]

        panel.beginSheetModal(for: window) { [weak self] response in
            guard let self = self, response == .OK else { return }
            let paths = panel.urls.map { $0.path }
            guard let jsonData = try? JSONSerialization.data(withJSONObject: paths),
                  let jsonStr = String(data: jsonData, encoding: .utf8) else { return }
            let repStr = replace ? "true" : "false"
            self.webView.evaluateJavaScript("window.__onNativeFilesSelected?.(\(jsonStr), \(repStr));", completionHandler: nil)
        }
    }

    private func presentNativeSavePdfPanel(defaultName: String, initialDir: String?) {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)

        let panel = NSSavePanel()
        panel.title = "Lưu dưới dạng PDF"
        panel.prompt = "Lưu PDF"
        panel.nameFieldLabel = "Tên file:"
        panel.nameFieldStringValue = defaultName.isEmpty ? "PicCrop.pdf" : defaultName
        panel.allowedContentTypes = [.pdf]
        panel.canCreateDirectories = true
        panel.isExtensionHidden = false
        if let dir = initialDir, !dir.isEmpty, FileManager.default.fileExists(atPath: dir) {
            panel.directoryURL = URL(fileURLWithPath: dir, isDirectory: true)
        }

        panel.beginSheetModal(for: window) { [weak self] response in
            guard let self = self, response == .OK, let url = panel.url else { return }
            guard let jsonData = try? JSONSerialization.data(withJSONObject: [url.path]),
                  let jsonStr = String(data: jsonData, encoding: .utf8) else { return }
            self.webView.evaluateJavaScript("window.__onNativeSavePdfPath?.(\(jsonStr)[0]);", completionHandler: nil)
        }

        // Đặt con trỏ & chọn sẵn phần tên file (trước .pdf) ngay lập tức để người dùng gõ tên mới luôn
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.06) {
            panel.makeKeyAndOrderFront(nil)
            if let field = Self.findSaveNameTextField(in: panel.contentView) {
                panel.makeFirstResponder(field)
                if let editor = panel.fieldEditor(false, for: field) {
                    let text = field.stringValue as NSString
                    let dotLoc = text.range(of: ".", options: .backwards).location
                    let selLen = (dotLoc != NSNotFound && dotLoc > 0) ? dotLoc : text.length
                    editor.selectedRange = NSRange(location: 0, length: selLen)
                }
            }
        }
    }

    private static func findSaveNameTextField(in view: NSView?) -> NSTextField? {
        guard let view = view else { return nil }
        for sub in view.subviews {
            if let tf = sub as? NSTextField, tf.isEditable, !tf.isHidden {
                return tf
            }
            if let found = findSaveNameTextField(in: sub) {
                return found
            }
        }
        return nil
    }

    private func presentNativePrintPdf(pdfPath: String, pageSize: String, orientation: String) {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)

        let url = URL(fileURLWithPath: pdfPath)
        guard let doc = PDFDocument(url: url) else {
            webView.evaluateJavaScript("window.__onNativePrintDone?.(false, 'Không đọc được file in tạm thời.');", completionHandler: nil)
            return
        }

        let printInfo = (NSPrintInfo.shared.copy() as? NSPrintInfo) ?? NSPrintInfo()
        let paperPts: NSSize
        switch pageSize.uppercased() {
        case "LETTER":
            paperPts = NSSize(width: 612.0, height: 792.0)
        case "A5":
            paperPts = NSSize(width: 419.53, height: 595.28)
        case "LEGAL":
            paperPts = NSSize(width: 612.0, height: 1008.0)
        default: // A4
            paperPts = NSSize(width: 595.28, height: 841.89)
        }
        printInfo.paperSize = paperPts
        printInfo.orientation = (orientation.lowercased() == "landscape") ? .landscape : .portrait
        printInfo.topMargin = 0
        printInfo.bottomMargin = 0
        printInfo.leftMargin = 0
        printInfo.rightMargin = 0
        printInfo.horizontalPagination = .fit
        printInfo.verticalPagination = .fit
        printInfo.isHorizontallyCentered = true
        printInfo.isVerticallyCentered = true

        guard let op = doc.printOperation(for: printInfo, scalingMode: .pageScaleToFit, autoRotate: true) else {
            webView.evaluateJavaScript("window.__onNativePrintDone?.(false, 'Không khởi tạo được hộp thoại in hệ thống.');", completionHandler: nil)
            return
        }

        op.showsPrintPanel = true
        op.showsProgressPanel = true
        op.jobTitle = "PicCrop"
        self.activePrintDoc = doc
        self.activePrintTempPath = pdfPath
        op.runModal(
            for: window,
            delegate: self,
            didRun: #selector(printOperationDidRun(_:success:contextInfo:)),
            contextInfo: nil
        )
    }

    @objc private func printOperationDidRun(_ op: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        let tempPath = activePrintTempPath
        activePrintDoc = nil
        activePrintTempPath = nil
        if let p = tempPath {
            try? FileManager.default.removeItem(atPath: p)
        }
        let okStr = success ? "true" : "false"
        webView?.evaluateJavaScript("window.__onNativePrintDone?.(\(okStr));", completionHandler: nil)
    }

    // MARK: - Tích hợp Apple Photos (PhotoKit native trên macOS)

    private func sendJSCallback(_ fnName: String, payload: Any) {
        guard let data = try? JSONSerialization.data(withJSONObject: payload),
              let jsonStr = String(data: data, encoding: .utf8) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.webView?.evaluateJavaScript("window.\(fnName)?.(\(jsonStr));", completionHandler: nil)
        }
    }

    private func applePhotosRequestAlbums() {
        let handler: (PHAuthorizationStatus) -> Void = { [weak self] status in
            guard let self = self else { return }
            let authorized = (status == .authorized || status == .limited)
            if !authorized {
                self.sendJSCallback("__onApplePhotosAlbums", payload: [
                    "authorized": false,
                    "error": "Chưa được cấp quyền truy cập Apple Photos. Hãy vào Cài đặt hệ thống → Quyền riêng tư & Bảo mật → Ảnh và bật PicCrop.",
                    "albums": []
                ])
                return
            }

            DispatchQueue.global(qos: .userInitiated).async {
                let imgOpts = PHFetchOptions()
                imgOpts.predicate = NSPredicate(format: "mediaType == %d", PHAssetMediaType.image.rawValue)

                var albums: [[String: Any]] = []
                let allCount = PHAsset.fetchAssets(with: .image, options: nil).count
                albums.append(["id": "all", "title": "Tất cả ảnh", "count": allCount, "kind": "smart"])

                let smartSpecs: [(String, String, PHAssetCollectionSubtype)] = [
                    ("favorites", "Yêu thích", .smartAlbumFavorites),
                    ("recents", "Gần đây", .smartAlbumRecentlyAdded),
                    ("screenshots", "Ảnh chụp màn hình", .smartAlbumScreenshots),
                ]
                for (aid, label, subtype) in smartSpecs {
                    let cols = PHAssetCollection.fetchAssetCollections(with: .smartAlbum, subtype: subtype, options: nil)
                    if let col = cols.firstObject {
                        let cnt = PHAsset.fetchAssets(in: col, options: imgOpts).count
                        if cnt > 0 {
                            albums.append(["id": aid, "title": label, "count": cnt, "kind": "smart"])
                        }
                    }
                }

                let userCols = PHAssetCollection.fetchAssetCollections(with: .album, subtype: .any, options: nil)
                userCols.enumerateObjects { col, _, _ in
                    let cnt = PHAsset.fetchAssets(in: col, options: imgOpts).count
                    if cnt > 0 {
                        albums.append([
                            "id": col.localIdentifier,
                            "title": col.localizedTitle ?? "Album",
                            "count": cnt,
                            "kind": "user"
                        ])
                    }
                }

                self.sendJSCallback("__onApplePhotosAlbums", payload: [
                    "authorized": true,
                    "albums": albums
                ])
            }
        }

        if #available(macOS 11.0, *) {
            PHPhotoLibrary.requestAuthorization(for: .readWrite, handler: handler)
        } else {
            PHPhotoLibrary.requestAuthorization(handler)
        }
    }

    private func fetchAssetsResult(for albumId: String) -> PHFetchResult<PHAsset> {
        let opts = PHFetchOptions()
        opts.predicate = NSPredicate(format: "mediaType == %d", PHAssetMediaType.image.rawValue)
        opts.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: false)]

        if albumId == "all" {
            return PHAsset.fetchAssets(with: .image, options: opts)
        }
        let smartMap: [String: PHAssetCollectionSubtype] = [
            "favorites": .smartAlbumFavorites,
            "recents": .smartAlbumRecentlyAdded,
            "screenshots": .smartAlbumScreenshots,
        ]
        if let subtype = smartMap[albumId] {
            let cols = PHAssetCollection.fetchAssetCollections(with: .smartAlbum, subtype: subtype, options: nil)
            if let col = cols.firstObject {
                return PHAsset.fetchAssets(in: col, options: opts)
            }
            return PHAsset.fetchAssets(withLocalIdentifiers: [], options: opts)
        }

        let cols = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [albumId], options: nil)
        if let col = cols.firstObject {
            return PHAsset.fetchAssets(in: col, options: opts)
        }
        return PHAsset.fetchAssets(with: .image, options: opts)
    }

    private func applePhotosFetchAssets(albumId: String, offset: Int, limit: Int) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            let fetchRes = self.fetchAssetsResult(for: albumId)
            let total = fetchRes.count
            let start = max(0, min(offset, total))
            let end = max(start, min(start + max(1, min(limit, 100)), total))

            let imgMgr = PHImageManager.default()
            let reqOpts = PHImageRequestOptions()
            reqOpts.deliveryMode = .highQualityFormat
            reqOpts.resizeMode = .fast
            reqOpts.isSynchronous = true
            reqOpts.isNetworkAccessAllowed = true

            let fmt = DateFormatter()
            fmt.dateFormat = "dd/MM/yyyy HH:mm"

            var items: [[String: Any]] = []
            for idx in start..<end {
                let asset = fetchRes.object(at: idx)
                let resources = PHAssetResource.assetResources(for: asset)
                let fname = resources.first?.originalFilename ?? "Photo_\(idx + 1).jpg"
                let fsize = (resources.first?.value(forKey: "fileSize") as? NSNumber)?.int64Value ?? 0
                var dataUrl = ""

                imgMgr.requestImage(
                    for: asset,
                    targetSize: CGSize(width: 260, height: 260),
                    contentMode: .aspectFit,
                    options: reqOpts
                ) { image, _ in
                    guard let nsImg = image,
                          let tiff = nsImg.tiffRepresentation,
                          let rep = NSBitmapImageRep(data: tiff),
                          let jpg = rep.representation(using: .jpeg, properties: [.compressionFactor: 0.78]) else {
                        return
                    }
                    dataUrl = "data:image/jpeg;base64,\(jpg.base64EncodedString())"
                }

                items.append([
                    "id": asset.localIdentifier,
                    "filename": fname,
                    "fileSize": fsize,
                    "width": asset.pixelWidth,
                    "height": asset.pixelHeight,
                    "isFavorite": asset.isFavorite,
                    "createdAt": asset.creationDate.map { fmt.string(from: $0) } ?? "",
                    "thumbDataUrl": dataUrl,
                ])
            }

            self.sendJSCallback("__onApplePhotosAssets", payload: [
                "albumId": albumId,
                "total": total,
                "offset": start,
                "assets": items,
            ])
        }
    }

    private func applePhotosImportAssets(assetIds: [String], replace: Bool) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            let fetchRes = PHAsset.fetchAssets(withLocalIdentifiers: assetIds, options: nil)
            var assetMap: [String: PHAsset] = [:]
            fetchRes.enumerateObjects { a, _, _ in
                assetMap[a.localIdentifier] = a
            }

            let tempDir = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)
                .appendingPathComponent("piccrop_aphotos_\(UUID().uuidString.prefix(8))", isDirectory: true)
            try? FileManager.default.createDirectory(at: tempDir, withIntermediateDirectories: true)

            let imgMgr = PHImageManager.default()
            let reqOpts = PHImageRequestOptions()
            reqOpts.deliveryMode = .highQualityFormat
            reqOpts.version = .current
            reqOpts.isSynchronous = true
            reqOpts.isNetworkAccessAllowed = true

            var imported: [[String: Any]] = []
            for (idx, aid) in assetIds.enumerated() {
                guard let asset = assetMap[aid] else { continue }
                let resources = PHAssetResource.assetResources(for: asset)
                let origName = resources.first?.originalFilename ?? "ApplePhoto_\(idx + 1).jpg"
                var exportedPath: String? = nil

                imgMgr.requestImageDataAndOrientation(for: asset, options: reqOpts) { data, dataUTI, _, _ in
                    guard let raw = data else { return }
                    var ext = (origName as NSString).pathExtension
                    if ext.isEmpty, let uti = dataUTI, let ut = UTType(uti), let pref = ut.preferredFilenameExtension {
                        ext = pref
                    }
                    if ext.isEmpty { ext = "jpg" }
                    let dst = tempDir.appendingPathComponent("\(idx + 1)_\(UUID().uuidString.prefix(6)).\(ext)")
                    if (try? raw.write(to: dst)) != nil {
                        exportedPath = dst.path
                    }
                }

                if let p = exportedPath {
                    imported.append([
                        "path": p,
                        "assetId": aid,
                        "filename": origName,
                    ])
                }
            }

            self.sendJSCallback("__onApplePhotosImported", payload: [
                "items": imported,
                "replace": replace,
            ])
        }
    }

    private func applePhotosHydrateAssets(items: [[String: Any]]) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            let assetIds = items.compactMap { $0["assetId"] as? String }
            let fetchRes = PHAsset.fetchAssets(withLocalIdentifiers: assetIds, options: nil)
            var assetMap: [String: PHAsset] = [:]
            fetchRes.enumerateObjects { a, _, _ in
                assetMap[a.localIdentifier] = a
            }

            let tempDir = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)
                .appendingPathComponent("piccrop_aphotos_\(UUID().uuidString.prefix(8))", isDirectory: true)
            try? FileManager.default.createDirectory(at: tempDir, withIntermediateDirectories: true)

            let imgMgr = PHImageManager.default()
            let reqOpts = PHImageRequestOptions()
            reqOpts.deliveryMode = .highQualityFormat
            reqOpts.version = .current
            reqOpts.isSynchronous = true
            reqOpts.isNetworkAccessAllowed = true

            var outItems: [[String: Any]] = []
            for (idx, entry) in items.enumerated() {
                guard let aid = entry["assetId"] as? String,
                      let asset = assetMap[aid] else { continue }
                let docId = (entry["docId"] as? String) ?? ""
                let resources = PHAssetResource.assetResources(for: asset)
                let origName = resources.first?.originalFilename ?? "ApplePhoto_\(idx + 1).jpg"
                var exportedPath: String? = nil

                imgMgr.requestImageDataAndOrientation(for: asset, options: reqOpts) { data, dataUTI, _, _ in
                    guard let raw = data else { return }
                    var ext = (origName as NSString).pathExtension
                    if ext.isEmpty, let uti = dataUTI, let ut = UTType(uti), let pref = ut.preferredFilenameExtension {
                        ext = pref
                    }
                    if ext.isEmpty { ext = "jpg" }
                    let dst = tempDir.appendingPathComponent("\(idx + 1)_\(UUID().uuidString.prefix(6)).\(ext)")
                    if (try? raw.write(to: dst)) != nil {
                        exportedPath = dst.path
                    }
                }

                if let p = exportedPath {
                    outItems.append([
                        "docId": docId,
                        "assetId": aid,
                        "path": p,
                        "filename": origName,
                    ])
                }
            }

            self.sendJSCallback("__onApplePhotosHydrated", payload: [
                "items": outItems,
            ])
        }
    }

    private func applePhotosSaveImages(paths: [String]) {
        let validPaths = paths.filter { FileManager.default.fileExists(atPath: $0) }
        guard !validPaths.isEmpty else {
            sendJSCallback("__onApplePhotosSaved", payload: ["savedCount": 0, "error": "Không có ảnh hợp lệ để lưu vào Apple Photos."])
            return
        }

        let performSave: () -> Void = { [weak self] in
            guard let self = self else { return }
            PHPhotoLibrary.shared().performChanges({
                for p in validPaths {
                    let url = URL(fileURLWithPath: p)
                    PHAssetCreationRequest.creationRequestForAssetFromImage(atFileURL: url)
                }
            }, completionHandler: { success, error in
                for p in validPaths {
                    try? FileManager.default.removeItem(atPath: p)
                }
                if success {
                    self.sendJSCallback("__onApplePhotosSaved", payload: ["savedCount": validPaths.count])
                } else {
                    let msg = error?.localizedDescription ?? "Không thể lưu ảnh vào Apple Photos."
                    self.sendJSCallback("__onApplePhotosSaved", payload: ["savedCount": 0, "error": msg])
                }
            })
        }

        if #available(macOS 11.0, *) {
            PHPhotoLibrary.requestAuthorization(for: .addOnly) { status in
                if status == .authorized || status == .limited {
                    performSave()
                } else {
                    self.sendJSCallback("__onApplePhotosSaved", payload: [
                        "savedCount": 0,
                        "error": "Chưa được cấp quyền lưu ảnh vào Apple Photos (Cài đặt hệ thống → Quyền riêng tư → Ảnh)."
                    ])
                }
            }
        } else {
            performSave()
        }
    }

    private func applePhotosToggleFavorite(assetId: String, isFavorite: Bool) {
        let res = PHAsset.fetchAssets(withLocalIdentifiers: [assetId], options: nil)
        guard let asset = res.firstObject else { return }
        PHPhotoLibrary.shared().performChanges({
            let req = PHAssetChangeRequest(for: asset)
            req.isFavorite = isFavorite
        }, completionHandler: { [weak self] success, error in
            self?.sendJSCallback("__onApplePhotosMutated", payload: [
                "action": "favorite",
                "assetId": assetId,
                "isFavorite": isFavorite,
                "success": success,
                "error": error?.localizedDescription ?? ""
            ])
        })
    }

    private func applePhotosDeleteAssets(assetIds: [String]) {
        let res = PHAsset.fetchAssets(withLocalIdentifiers: assetIds, options: nil)
        guard res.count > 0 else { return }
        PHPhotoLibrary.shared().performChanges({
            PHAssetChangeRequest.deleteAssets(res)
        }, completionHandler: { [weak self] success, error in
            self?.sendJSCallback("__onApplePhotosMutated", payload: [
                "action": "delete",
                "assetIds": assetIds,
                "success": success,
                "error": error?.localizedDescription ?? ""
            ])
        })
    }

    // MARK: - Mở file ảnh trực tiếp từ Finder / Kéo vào Dock / Trình xem ảnh mặc định

    func application(_ sender: NSApplication, openFile filename: String) -> Bool {
        handleExternalOpenPaths([filename])
        return true
    }

    func application(_ sender: NSApplication, openFiles filenames: [String]) {
        handleExternalOpenPaths(filenames)
        sender.reply(toOpenOrPrint: .success)
    }

    func application(_ application: NSApplication, open urls: [URL]) {
        let paths = urls.filter { $0.isFileURL }.map { $0.path }
        handleExternalOpenPaths(paths)
    }

    private func handleExternalOpenPaths(_ paths: [String]) {
        let valid = paths.filter { !$0.isEmpty }
        guard !valid.isEmpty else { return }
        if !webViewReady {
            pendingOpenPaths.append(contentsOf: valid)
            return
        }
        deliverExternalPathsToJS(valid)
    }

    private func deliverExternalPathsToJS(_ paths: [String]) {
        guard let jsonData = try? JSONSerialization.data(withJSONObject: paths),
              let jsonStr = String(data: jsonData, encoding: .utf8) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.window?.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            self?.webView?.evaluateJavaScript("window.__onNativeOpenExternalFiles?.(\(jsonStr));", completionHandler: nil)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        let isDark = window.appearance?.name == .darkAqua
        let theme = isDark ? "dark" : "light"
        webView.evaluateJavaScript("document.documentElement.setAttribute('data-theme', '\(theme)');", completionHandler: nil)
        webViewReady = true
        if !pendingOpenPaths.isEmpty {
            let batch = pendingOpenPaths
            pendingOpenPaths.removeAll()
            deliverExternalPathsToJS(batch)
        }
    }

    // MARK: - Native macOS Menu Bar

    private func triggerJS(_ expr: String) {
        webView?.evaluateJavaScript(expr, completionHandler: nil)
    }

    private func buildMainMenu() {
        let mainMenu = NSMenu()

        // 1. PicCrop Menu
        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu(title: "PicCrop")
        appMenu.addItem(withTitle: "Giới thiệu PicCrop", action: #selector(showAbout), keyEquivalent: "")
        appMenu.addItem(withTitle: "Đặt làm trình xem ảnh mặc định…", action: #selector(setAsDefaultImageViewer), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Khôi phục mặc định…", action: #selector(menuResetDefaults), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Ẩn PicCrop", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let hideOthers = appMenu.addItem(withTitle: "Ẩn các ứng dụng khác", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        hideOthers.keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(withTitle: "Hiện tất cả", action: #selector(NSApplication.unhideAllApplications(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Thoát PicCrop", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu

        // 2. File
        let fileMenuItem = NSMenuItem()
        mainMenu.addItem(fileMenuItem)
        let fileMenu = NSMenu(title: "File")
        fileMenu.addItem(withTitle: "Mở ảnh…", action: #selector(menuOpen), keyEquivalent: "o")
        let addItem = fileMenu.addItem(withTitle: "Thêm ảnh vào danh sách…", action: #selector(menuAdd), keyEquivalent: "O")
        addItem.keyEquivalentModifierMask = [.command, .shift]
        fileMenu.addItem(withTitle: "Apple Photos…", action: #selector(menuApplePhotos), keyEquivalent: "")
        fileMenu.addItem(withTitle: "Đặt thư mục mặc định khi mở…", action: #selector(menuPickDefaultFolder), keyEquivalent: "")
        fileMenu.addItem(NSMenuItem.separator())
        fileMenu.addItem(withTitle: "Save", action: #selector(menuSave), keyEquivalent: "s")
        let saveAs = fileMenu.addItem(withTitle: "Save As…", action: #selector(menuSaveAs), keyEquivalent: "S")
        saveAs.keyEquivalentModifierMask = [.command, .shift]
        fileMenu.addItem(withTitle: "Lưu vào Apple Photos…", action: #selector(menuSaveToApplePhotos), keyEquivalent: "")
        fileMenu.addItem(withTitle: "Đổi tên file ảnh… (F2)", action: #selector(menuRename), keyEquivalent: "r")
        fileMenu.addItem(withTitle: "Chuyển vào Thùng rác…", action: #selector(menuDeleteFromComputer), keyEquivalent: "\u{8}")
        fileMenu.addItem(NSMenuItem.separator())
        fileMenu.addItem(withTitle: "Print to ...", action: #selector(menuExportPdf), keyEquivalent: "p")
        fileMenu.addItem(NSMenuItem.separator())
        fileMenu.addItem(withTitle: "Đóng cửa sổ", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        fileMenuItem.submenu = fileMenu

        // 3. Chỉnh sửa (Edit — giữ đầy đủ Cut/Copy/Paste/SelectAll native cho NSOpenPanel & ô nhập)
        let editMenuItem = NSMenuItem()
        mainMenu.addItem(editMenuItem)
        let editMenu = NSMenu(title: "Chỉnh sửa")
        editMenu.addItem(withTitle: "Hoàn tác", action: #selector(menuUndo), keyEquivalent: "z")
        let redo = editMenu.addItem(withTitle: "Làm lại", action: #selector(menuRedo), keyEquivalent: "Z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "Cắt", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "Sao chép", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Dán", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Chọn tất cả", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "Crop ảnh tự động", action: #selector(menuAutoCrop), keyEquivalent: "t")
        editMenu.addItem(withTitle: "Chỉnh 4 góc (Kính lúp)", action: #selector(menuQuadCrop), keyEquivalent: "k")
        editMenu.addItem(withTitle: "Xoay phải 90°", action: #selector(menuRotateCW), keyEquivalent: "")
        editMenu.addItem(withTitle: "Tối ưu ảnh tự động", action: #selector(menuAutoTune), keyEquivalent: "")
        editMenu.addItem(withTitle: "Xóa nền (Remove Background)", action: #selector(menuRemoveBg), keyEquivalent: "")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "Khôi phục mặc định…", action: #selector(menuResetDefaults), keyEquivalent: "")
        editMenuItem.submenu = editMenu

        // 4. Hiển thị (View)
        let viewMenuItem = NSMenuItem()
        mainMenu.addItem(viewMenuItem)
        let viewMenu = NSMenu(title: "Hiển thị")
        viewMenu.addItem(withTitle: "Ẩn/Hiện thanh công cụ bên phải", action: #selector(menuToggleInspector), keyEquivalent: "\\")
        let inspStartItem = NSMenuItem(
            title: "Hiện thanh công cụ bên phải khi mở ứng dụng",
            action: #selector(menuToggleInspectorOnOpen),
            keyEquivalent: ""
        )
        inspStartItem.state = .on
        viewMenu.addItem(inspStartItem)
        self.inspectorStartupMenuItem = inspStartItem
        viewMenu.addItem(NSMenuItem.separator())
        viewMenu.addItem(withTitle: "Đổi giao diện Sáng / Tối", action: #selector(menuToggleTheme), keyEquivalent: "d")
        viewMenuItem.submenu = viewMenu

        // 5. Cửa sổ (Window)
        let winMenuItem = NSMenuItem()
        mainMenu.addItem(winMenuItem)
        let winMenu = NSMenu(title: "Cửa sổ")
        winMenu.addItem(withTitle: "Thu nhỏ", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        winMenu.addItem(withTitle: "Phóng to", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        winMenuItem.submenu = winMenu

        NSApp.mainMenu = mainMenu
        NSApp.windowsMenu = winMenu
    }

    @objc private func setAsDefaultImageViewer() {
        let bundleId = Bundle.main.bundleIdentifier ?? "com.piccrop.app"
        let utis: [(String, String)] = [
            ("public.jpeg", "JPEG"),
            ("public.png", "PNG"),
            ("public.heic", "HEIC"),
            ("public.heif", "HEIF"),
            ("public.avif", "AVIF"),
            ("org.webmproject.webp", "WEBP"),
            ("public.tiff", "TIFF"),
            ("com.microsoft.bmp", "BMP"),
            ("com.compuserve.gif", "GIF"),
            ("public.jpeg-2000", "JP2"),
            ("com.microsoft.ico", "ICO"),
        ]
        var okNames: [String] = []
        var failNames: [String] = []
        for (uti, label) in utis {
            let status = LSSetDefaultRoleHandlerForContentType(uti as CFString, .all, bundleId as CFString)
            if status == noErr {
                okNames.append(label)
            } else {
                failNames.append(label)
            }
        }

        let alert = NSAlert()
        if failNames.isEmpty {
            alert.alertStyle = .informational
            alert.messageText = "Đã đặt PicCrop làm trình xem ảnh mặc định"
            alert.informativeText = "Các định dạng \(okNames.joined(separator: ", ")) hiện sẽ mở trực tiếp bằng PicCrop khi bạn nhấp đúp trong Finder."
        } else {
            alert.alertStyle = .warning
            alert.messageText = "Cần xác nhận trong Finder để hoàn tất"
            var detail = ""
            if !okNames.isEmpty {
                detail += "Đã đặt thành công: \(okNames.joined(separator: ", ")).\n\n"
            }
            detail += "Với \(failNames.joined(separator: ", ")), hãy nhấp chuột phải vào 1 file ảnh trong Finder → Lấy thông tin (⌘I) → mục \"Mở bằng\" chọn PicCrop → nhấn \"Thay đổi tất cả…\"."
            alert.informativeText = detail
        }
        alert.addButton(withTitle: "OK")
        if let win = self.window {
            alert.beginSheetModal(for: win, completionHandler: nil)
        } else {
            alert.runModal()
        }
    }

    @objc private func showAbout() {
        let alert = NSAlert()
        alert.messageText = "PicCrop"
        alert.informativeText = """
        Ứng dụng Crop ảnh tự động

        Tác giả: Lưu Thành Trung
        Email: trunglt@co-opbank.vn
        """
        alert.alertStyle = .informational
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }

    @objc private func menuOpen() { triggerJS("window.__openFiles?.(true);") }
    @objc private func menuAdd() { triggerJS("window.__openFiles?.(false);") }
    @objc private func menuApplePhotos() { triggerJS("window.__openApplePhotos?.();") }
    @objc private func menuPickDefaultFolder() { triggerJS("window.__pickDefaultStartupFolder?.();") }
    @objc private func menuSave() { triggerJS("document.getElementById('btnSave')?.click();") }
    @objc private func menuSaveAs() { triggerJS("document.getElementById('btnSaveAs')?.click();") }
    @objc private func menuSaveToApplePhotos() { triggerJS("window.__saveToApplePhotos?.();") }
    @objc private func menuRename() { triggerJS("window.__openRenameCurrent?.();") }
    @objc private func menuDeleteFromComputer() { triggerJS("window.__deleteFromComputer?.();") }
    @objc private func menuExportPdf() { triggerJS("window.__openExportPdf?.();") }
    @objc private func menuUndo() { triggerJS("document.getElementById('btnUndo')?.click();") }
    @objc private func menuRedo() { triggerJS("document.getElementById('btnRedo')?.click();") }
    @objc private func menuAutoCrop() { triggerJS("document.getElementById('btnAutoCropSmart')?.click();") }
    @objc private func menuQuadCrop() { triggerJS("document.getElementById('btnOpenQuadCrop')?.click();") }
    @objc private func menuRotateCW() { triggerJS("document.getElementById('btnRotCW')?.click();") }
    @objc private func menuAutoTune() { triggerJS("document.getElementById('btnAutoTune')?.click();") }
    @objc private func menuRemoveBg() { triggerJS("document.getElementById('btnRemoveBg')?.click();") }
    @objc private func menuResetDefaults() { triggerJS("window.__resetAppDefaults?.();") }
    @objc private func menuToggleInspector() { triggerJS("document.getElementById('btnToggleInspector')?.click();") }
    @objc private func menuToggleInspectorOnOpen() { triggerJS("window.__toggleInspectorOnOpen?.();") }
    @objc private func menuToggleTheme() { triggerJS("document.getElementById('btnTheme')?.click();") }

    // MARK: - Custom Native macOS Squircle Dock Icon

    static func renderAppIcon(pixelSize: CGFloat = 512) -> NSImage {
        let size = NSSize(width: pixelSize, height: pixelSize)
        let img = NSImage(size: size)
        img.lockFocus()
        defer { img.unlockFocus() }

        guard let ctx = NSGraphicsContext.current?.cgContext else { return img }
        let s = pixelSize / 512.0
        ctx.scaleBy(x: s, y: s)

        let bounds = CGRect(x: 32, y: 32, width: 448, height: 448)
        let bgPath = NSBezierPath(roundedRect: bounds, xRadius: 100, yRadius: 100)

        // Nền xanh Apple gradient mượt mà
        let colors = [
            NSColor(calibratedRed: 0.16, green: 0.58, blue: 1.0, alpha: 1.0).cgColor,
            NSColor(calibratedRed: 0.02, green: 0.38, blue: 0.92, alpha: 1.0).cgColor,
        ] as CFArray
        if let grad = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: [0.0, 1.0]) {
            ctx.saveGState()
            bgPath.addClip()
            ctx.drawLinearGradient(
                grad,
                start: CGPoint(x: 256, y: 480),
                end: CGPoint(x: 256, y: 32),
                options: []
            )
            ctx.restoreGState()
        }

        // Tờ tài liệu trắng ở giữa + 4 góc crop mảnh
        let docRect = CGRect(x: 150, y: 122, width: 212, height: 268)
        let docPath = NSBezierPath(roundedRect: docRect, xRadius: 24, yRadius: 24)
        NSColor.white.withAlphaComponent(0.95).setFill()
        docPath.fill()

        // 3 dòng nội dung tối giản trên tờ tài liệu
        NSColor(calibratedRed: 0.15, green: 0.45, blue: 0.92, alpha: 0.30).setFill()
        for idx in 0..<3 {
            let lineRect = CGRect(x: 184, y: 300 - idx * 46, width: idx == 2 ? 105 : 144, height: 14)
            NSBezierPath(roundedRect: lineRect, xRadius: 7, yRadius: 7).fill()
        }

        // 4 góc crop trắng sáng bao quanh tài liệu
        NSColor.white.withAlphaComponent(0.92).setStroke()
        let cornerPath = NSBezierPath()
        cornerPath.lineWidth = 14
        cornerPath.lineCapStyle = .round
        cornerPath.lineJoinStyle = .round
        let pad: CGFloat = 24
        let arm: CGFloat = 34
        let l = docRect.minX - pad
        let r = docRect.maxX + pad
        let b = docRect.minY - pad
        let t = docRect.maxY + pad
        // TL
        cornerPath.move(to: CGPoint(x: l, y: t - arm))
        cornerPath.line(to: CGPoint(x: l, y: t))
        cornerPath.line(to: CGPoint(x: l + arm, y: t))
        // TR
        cornerPath.move(to: CGPoint(x: r - arm, y: t))
        cornerPath.line(to: CGPoint(x: r, y: t))
        cornerPath.line(to: CGPoint(x: r, y: t - arm))
        // BR
        cornerPath.move(to: CGPoint(x: r, y: b + arm))
        cornerPath.line(to: CGPoint(x: r, y: b))
        cornerPath.line(to: CGPoint(x: r - arm, y: b))
        // BL
        cornerPath.move(to: CGPoint(x: l + arm, y: b))
        cornerPath.line(to: CGPoint(x: l, y: b))
        cornerPath.line(to: CGPoint(x: l, y: b + arm))
        cornerPath.stroke()

        return img
    }

    private func makeAppIcon() -> NSImage {
        let fm = FileManager.default
        var candidates: [URL] = []
        if let resURL = Bundle.main.resourceURL {
            candidates.append(resURL.appendingPathComponent("PicCrop.icns"))
            candidates.append(resURL.appendingPathComponent("app/smart_doc_studio/assets/PicCrop.png"))
        }
        // Chế độ chạy phát triển trực tiếp từ smart_doc_studio/native_mac/PicCrop.app
        let bundleDir = Bundle.main.bundleURL.deletingLastPathComponent()
        candidates.append(bundleDir.deletingLastPathComponent().appendingPathComponent("assets/PicCrop.png"))
        for url in candidates {
            if fm.fileExists(atPath: url.path), let img = NSImage(contentsOf: url) {
                return img
            }
        }
        return AppDelegate.renderAppIcon(pixelSize: 512)
    }
}

let args = CommandLine.arguments

// Chế độ xuất PNG icon 1024x1024 để build.py đóng gói PicCrop.icns
if args.count >= 3 && args[1] == "--export-icon" {
    let outPath = args[2]
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: 1024,
        pixelsHigh: 1024,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .calibratedRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!
    rep.size = NSSize(width: 1024, height: 1024)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let icon = AppDelegate.renderAppIcon(pixelSize: 1024)
    icon.draw(in: NSRect(x: 0, y: 0, width: 1024, height: 1024))
    NSGraphicsContext.restoreGraphicsState()
    if let png = rep.representation(using: .png, properties: [:]) {
        try! png.write(to: URL(fileURLWithPath: outPath))
        exit(0)
    }
    exit(1)
}

var initialURL: URL? = nil
for arg in args.dropFirst() {
    if arg.hasPrefix("http://") || arg.hasPrefix("https://"), let u = URL(string: arg) {
        initialURL = u
        break
    }
}

let app = NSApplication.shared
let delegate = AppDelegate(url: initialURL)
app.delegate = delegate
app.run()
