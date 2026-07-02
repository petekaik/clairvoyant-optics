import Foundation

/// Unix domain socket IPC client (JSON newline-delimited).
/// Provides a shared observable connection status for the whole app.
@MainActor
final class IPCClient: ObservableObject {
    private var socket: Int32 = -1
    private let path: String
    private let maxRetry: Int = 3
    private let timeoutSeconds: TimeInterval = 2.0
    private var monitorTask: Task<Void, Never>? = nil
    private var reconnectTask: Task<Void, Never>? = nil

    @Published var status: ConnectionStatus = .disconnected
    @Published var lastError: String? = nil

    enum ConnectionStatus: String, CaseIterable {
        case connected, connecting, disconnected

        var colorName: String {
            switch self {
            case .connected: return "green"
            case .connecting: return "orange"
            case .disconnected: return "red"
            }
        }

        var label: String {
            switch self {
            case .connected: return "Connected"
            case .connecting: return "Connecting…"
            case .disconnected: return "Disconnected"
            }
        }
    }

    init(socketPath: String? = nil) {
        self.path = socketPath ?? (FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(".clairvoyant-optics/ipc.sock").path)
        startMonitoring()
    }

    func stopMonitoring() {
        monitorTask?.cancel()
        reconnectTask?.cancel()
        monitorTask = nil
        reconnectTask = nil
        disconnect()
    }

    deinit {
        // Swift actor rules prevent calling MainActor-isolated methods from deinit.
        // In practice the app singleton will call stopMonitoring() explicitly or
        // the actor will discard the instance before deallocation.
    }

    // MARK: - Connection lifecycle

    func connect() -> Bool {
        disconnect()
        socket = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard socket >= 0 else {
            lastError = "socket() failed"
            status = .disconnected
            return false
        }
        var addr = sockaddr_un()
        addr.sun_family = sa_family_t(AF_UNIX)
        let cPath = path.cString(using: .utf8)!
        strncpy(&addr.sun_path.0, cPath, MemoryLayout.size(ofValue: addr.sun_path) - 1)
        let len = path.count + MemoryLayout<sa_family_t>.size + 1
        let ok = withUnsafePointer(to: &addr) { ptr in
            ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { sa in
                Darwin.connect(socket, sa, socklen_t(len)) == 0
            }
        }
        if !ok {
            disconnect()
            lastError = "connect() failed"
            status = .disconnected
            return false
        }
        status = .connected
        lastError = nil
        return true
    }

    func disconnect() {
        if socket >= 0 {
            Darwin.close(socket)
        }
        socket = -1
        if status == .connected || status == .connecting {
            status = .disconnected
        }
    }

    // MARK: - Auto-start / reconnect loop

    private func startMonitoring() {
        haltMonitoring()
        monitorTask = Task {
            while !Task.isCancelled {
                if status != .connected {
                    _ = connect()
                    if status == .connected { break }
                    status = .connecting
                    try? await Task.sleep(nanoseconds: 5_000_000_000)
                } else {
                    try? await Task.sleep(nanoseconds: 1_000_000_000)
                }
            }
        }
    }

    private func haltMonitoring() {
        monitorTask?.cancel()
        reconnectTask?.cancel()
        monitorTask = nil
        reconnectTask = nil
        disconnect()
    }

    private func scheduleReconnect() {
        reconnectTask?.cancel()
        reconnectTask = Task {
            try? await Task.sleep(nanoseconds: 5_000_000_000)
            if Task.isCancelled { return }
            if status != .connected {
                _ = connect()
            }
        }
    }

    // MARK: - Request/response

    func call(method: String, params: [String: Any] = [:]) async -> [String: Any]? {
        var attempts = 0
        while attempts < maxRetry {
            if socket < 0 {
                if !connect() {
                    attempts += 1
                    try? await Task.sleep(nanoseconds: 50_000_000)
                    continue
                }
            }
            if let resp = await sendOnce(method: method, params: params) {
                if status != .connected { status = .connected }
                return resp
            }
            disconnect()
            attempts += 1
            status = .connecting
            try? await Task.sleep(nanoseconds: 50_000_000)
        }
        status = .disconnected
        scheduleReconnect()
        return nil
    }

    private func sendOnce(method: String, params: [String: Any]) async -> [String: Any]? {
        let id = UUID().uuidString
        var payload: [String: Any] = ["id": id, "method": method]
        if !params.isEmpty { payload["params"] = params }
        do {
            let data = try JSONSerialization.data(withJSONObject: payload, options: [])
            let line = data + Data([0x0A])
            let sent = line.withUnsafeBytes { buf -> Int in
                guard let base = buf.baseAddress else { return -1 }
                return Darwin.write(socket, base, buf.count)
            }
            if sent != line.count {
                lastError = "write() partial"
                return nil
            }
        } catch {
            lastError = error.localizedDescription
            return nil
        }
        return await readResponse(expectedId: id)
    }

    private func readResponse(expectedId: String) async -> [String: Any]? {
        var buffer = Data()
        var tmp = [UInt8](repeating: 0, count: 4096)
        let deadline = Date().addingTimeInterval(timeoutSeconds)
        while Date() < deadline {
            let n = Darwin.read(socket, &tmp, tmp.count)
            if n > 0 {
                buffer.append(contentsOf: tmp.prefix(n))
                if let newline = buffer.firstIndex(of: 0x0A) {
                    let line = buffer.prefix(newline)
                    buffer.removeSubrange(...newline)
                    do {
                        guard let json = try JSONSerialization.jsonObject(with: line) as? [String: Any] else {
                            lastError = "malformed JSON object"
                            return nil
                        }
                        if let err = json["error"] as? [String: Any] {
                            lastError = err["message"] as? String ?? json["error"] as? String
                            return nil
                        }
                        return json["result"] as? [String: Any] ?? json
                    } catch {
                        lastError = "JSON parse error: \(error.localizedDescription)"
                        return nil
                    }
                }
            } else if n == 0 {
                lastError = "socket closed"
                return nil
            } else if n < 0 && errno != EAGAIN && errno != EINTR {
                lastError = String(cString: strerror(errno))
                return nil
            } else {
                try? await Task.sleep(nanoseconds: 10_000_000)
            }
        }
        lastError = "timeout"
        return nil
    }
}
