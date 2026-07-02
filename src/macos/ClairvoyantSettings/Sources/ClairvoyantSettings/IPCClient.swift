import Foundation

/// Unix domain socket IPC client (JSON newline-delimited).
actor IPCClient {
    private var socket: Int32 = -1
    private var path: String
    private let maxRetry: Int = 3
    private(set) var lastError: String? = nil
    
    init(socketPath: String? = nil) {
        self.path = socketPath ?? (FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(".clairvoyant-optics/ipc.sock").path)
    }
    
    func connect() async -> Bool {
        disconnect()
        socket = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard socket >= 0 else { lastError = "socket() failed"; return false }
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
            return false
        }
        return true
    }
    
    func disconnect() {
        if socket >= 0 {
            Darwin.close(socket)
        }
        socket = -1
    }
    
    func call(method: String, params: [String: Any] = [:]) async -> [String: Any]? {
        var attempts = 0
        while attempts < maxRetry {
            if socket < 0, await !connect() {
                attempts += 1
                try? await Task.sleep(nanoseconds: 50_000_000)
                continue
            }
            if let resp = await sendOnce(method: method, params: params) {
                return resp
            }
            disconnect()
            attempts += 1
        }
        return nil
    }
    
    private func sendOnce(method: String, params: [String: Any]) async -> [String: Any]? {
        let id = UUID().uuidString
        var payload: [String: Any] = ["id": id, "method": method]
        if !params.isEmpty { payload["params"] = params }
        do {
            let data = try JSONSerialization.data(withJSONObject: payload, options: [])
            let line = data + Data([0x0A])
            let sent = line.withUnsafeBytes { buf in
                Darwin.write(socket, buf.baseAddress!, buf.count)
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
        let deadline = Date().addingTimeInterval(2.0)
        while Date() < deadline {
            let n = Darwin.read(socket, &tmp, tmp.count)
            if n > 0 {
                buffer.append(contentsOf: tmp.prefix(n))
                if let newline = buffer.firstIndex(of: 0x0A) {
                    let line = buffer.prefix(newline)
                    buffer.removeSubrange(...newline)
                    if let json = try? JSONSerialization.jsonObject(with: line) as? [String: Any] {
                        if let err = json["error"] as? [String: Any] {
                            lastError = err["message"] as? String
                            return nil
                        }
                        return json["result"] as? [String: Any] ?? json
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
