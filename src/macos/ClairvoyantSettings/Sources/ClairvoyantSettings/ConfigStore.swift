import Foundation
import SwiftUI
import Combine

/// Unified config store using IPC primarily, with fallback to direct YAML.
@MainActor
class ConfigStore: ObservableObject {
    @Published var config: [String: Any] = [:]
    @Published var cameras: [[String: Any]] = []
    @Published var lastError: String? = nil

    let ipc = IPCClient()
    private let configDir: URL
    private let configFile: URL
    private var saveTask: Task<Void, Never>? = nil
    private var loadTask: Task<Void, Never>? = nil

    init() {
        configDir = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(".clairvoyant-optics")
        configFile = configDir.appendingPathComponent("config.yaml")
        loadTask = Task { await load() }
    }

    var connected: Bool { ipc.status == .connected }

    func load() async {
        if let result = await ipc.call(method: "config.get") {
            config = flatten(daemonConfig: result)
            lastError = nil
        } else {
            config = loadYAMLDirectly()
            lastError = ipc.lastError ?? "daemon unreachable"
        }
        cameras = config["cameras"] as? [[String: Any]] ?? []
    }

    func set(section: String, key: String, value: Any) {
        let valueToSend = coerce(value, forKey: key)
        saveTask?.cancel()
        saveTask = Task {
            try? await Task.sleep(nanoseconds: 100_000_000)
            if Task.isCancelled { return }
            if let result = await ipc.call(method: "config.set", params: [
                "section": section, "key": key, "value": valueToSend
            ]) {
                if let ok = result["ok"] as? Bool, ok {
                    await load()
                    return
                }
            }
            fallbackSave(section: section, key: key, value: valueToSend)
            await load()
        }
    }

    func setCameras(_ cameras: [[String: Any]]) {
        self.cameras = cameras
        saveTask?.cancel()
        saveTask = Task {
            try? await Task.sleep(nanoseconds: 100_000_000)
            if Task.isCancelled { return }
            if let result = await ipc.call(method: "config.set", params: [
                "section": "cameras", "key": "cameras", "value": cameras
            ]) {
                if let ok = result["ok"] as? Bool, ok {
                    await load()
                    return
                }
            }
            fallbackSaveCameras(cameras)
            await load()
        }
    }

    func reload() {
        Task { await load() }
    }

    func resetToDefaults() {
        let defaults = defaultYAML()
        saveTask?.cancel()
        saveTask = Task {
            if let result = await ipc.call(method: "config.set", params: [
                "section": "general", "key": "reset", "value": true
            ]) {
                if let ok = result["ok"] as? Bool, ok {
                    await load()
                    return
                }
            }
            fallbackWriteYAML(defaults)
            await load()
        }
    }

    // MARK: - Fallback YAML

    private func loadYAMLDirectly() -> [String: Any] {
        guard FileManager.default.fileExists(atPath: configFile.path),
              let text = try? String(contentsOf: configFile, encoding: .utf8) else { return defaults() }
        guard let yaml = parseYAML(text) else { return defaults() }
        return flatten(daemonConfig: yaml)
    }

    private func fallbackSave(section: String, key: String, value: Any) {
        var yaml = (try? parseYAML(String(contentsOf: configFile, encoding: .utf8))) ?? [:]
        if section == "cameras" {
            yaml[section] = value
        } else {
            var sec = yaml[section] as? [String: Any] ?? [:]
            sec[key] = value
            yaml[section] = sec
        }
        writeYAML(yaml)
    }

    private func fallbackSaveCameras(_ cameras: [[String: Any]]) {
        var yaml = (try? parseYAML(String(contentsOf: configFile, encoding: .utf8))) ?? [:]
        yaml["cameras"] = cameras
        writeYAML(yaml)
    }

    private func fallbackWriteYAML(_ yaml: [String: Any]) {
        writeYAML(yaml)
    }

    private func writeYAML(_ yaml: [String: Any]) {
        try? FileManager.default.createDirectory(at: configDir, withIntermediateDirectories: true)
        let text = dumpYAML(yaml)
        try? text.write(to: configFile, atomically: true, encoding: .utf8)
    }

    // MARK: - Coercion / flatten helpers

    private func defaults() -> [String: Any] {
        return [
            "log_level": "INFO",
            "launch_at_login": false,
            "auto_update": false,
            "error_reporting": false,
            "home_ssids": "",
            "cameras": [],
            "notifications_enabled": true,
            "notify_on_family": true,
            "notify_on_unknown": true,
            "notification_sound_family": "default",
            "notification_sound_alert": "alarm",
            "notification_dnd_start": "",
            "notification_dnd_end": "",
            "api_enabled": true,
            "api_host": "127.0.0.1",
            "api_port": 8765,
        ]
    }

    private func defaultYAML() -> [String: Any] {
        return [
            "general": ["log_level": "INFO", "launch_at_login": false],
            "web": ["enabled": true, "host": "127.0.0.1", "port": 8765],
            "notifications": [
                "enabled": true,
                "notify_on_family": true,
                "notify_on_unknown": true,
                "sound_family": "default",
                "sound_alert": "alarm",
                "dnd_start": "",
                "dnd_end": "",
            ],
            "battery": ["home_ssids": []],
            "telemetry": ["auto_update": false, "error_reporting": false],
            "cameras": [],
        ]
    }

    private func flatten(daemonConfig raw: [String: Any]) -> [String: Any] {
        var cfg = defaults()
        for (section, data) in raw {
            if section == "cameras", let list = data as? [[String: Any]] {
                cfg["cameras"] = list
                continue
            }
            guard let dict = data as? [String: Any] else {
                if section == "cameras" {
                    cfg["cameras"] = data
                }
                continue
            }
            let prefix = section == "web" ? "api_" : ""
            for (k, v) in dict {
                if section == "notifications" {
                    if k == "enabled" { cfg["notifications_enabled"] = v }
                    else if k == "dnd_start" { cfg["notification_dnd_start"] = v }
                    else if k == "dnd_end" { cfg["notification_dnd_end"] = v }
                    else if k == "sound_family" { cfg["notification_sound_family"] = v }
                    else if k == "sound_alert" { cfg["notification_sound_alert"] = v }
                    else { cfg[k] = v }
                } else if section == "battery", k == "home_ssids", let list = v as? [String] {
                    cfg["home_ssids"] = list.joined(separator: ", ")
                } else if section == "battery" {
                    cfg[k] = v
                } else {
                    cfg["\(prefix)\(k)"] = v
                }
            }
        }
        return cfg
    }

    private func coerce(_ value: Any, forKey key: String) -> Any {
        if key == "home_ssids" {
            return String(describing: value).split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        }
        return value
    }
}

// MARK: - Minimal YAML parser/dumper

private func parseYAML(_ text: String) -> [String: Any]? {
    var result: [String: Any] = [:]
    var currentSection: String? = nil
    var sectionData: [String: Any] = [:]
    var cameraList: [[String: Any]] = []
    var currentCamera: [String: Any]? = nil
    var cameraIndent = -1

    for rawLine in text.components(separatedBy: .newlines) {
        let trimmed = rawLine.trimmingCharacters(in: .whitespaces)
        if trimmed.isEmpty || trimmed.hasPrefix("#") { continue }
        let indent = rawLine.prefix { $0 == " " || $0 == "\t" }.count

        // Top-level section
        if indent == 0, trimmed.hasSuffix(":") {
            if let sec = currentSection { result[sec] = sec == "cameras" ? cameraList : sectionData }
            currentSection = String(trimmed.dropLast())
            sectionData = [:]
            cameraList = []
            currentCamera = nil
            cameraIndent = -1
            continue
        }

        guard let sec = currentSection else { continue }

        if sec == "cameras" {
            if trimmed.hasPrefix("- ") {
                if let cam = currentCamera { cameraList.append(cam) }
                currentCamera = [:]
                cameraIndent = indent
                let rest = String(trimmed.dropFirst(2))
                parsePair(rest, into: &currentCamera!)
            } else if var cam = currentCamera, indent > cameraIndent {
                parsePair(trimmed, into: &cam)
                currentCamera = cam
            }
            continue
        }

        parsePair(trimmed, into: &sectionData)
    }
    if let sec = currentSection { result[sec] = sec == "cameras" ? cameraList : sectionData }
    return result
}

private func parsePair(_ line: String, into dict: inout [String: Any]) {
    guard let colon = line.firstIndex(of: ":") else { return }
    let key = String(line[..<colon]).trimmingCharacters(in: .whitespaces)
    var value = String(line[line.index(after: colon)...]).trimmingCharacters(in: .whitespaces)
    if value.hasPrefix("\"") && value.hasSuffix("\"") {
        value = String(value.dropFirst().dropLast())
    } else if value.hasPrefix("'") && value.hasSuffix("'") {
        value = String(value.dropFirst().dropLast())
    }
    if let b = Bool(fromYAML: value) { dict[key] = b }
    else if let i = Int(value) { dict[key] = i }
    else if let f = Double(value) { dict[key] = f }
    else if value == "[]" { dict[key] = [String]() }
    else { dict[key] = value }
}

private extension Bool {
    init?(fromYAML: String) {
        switch fromYAML.lowercased() {
        case "true", "yes", "on", "1": self = true
        case "false", "no", "off", "0": self = false
        default: return nil
        }
    }
}

private func dumpYAML(_ yaml: [String: Any]) -> String {
    var lines = ["# Clairvoyant-Optics v5.0 Configuration", ""]
    for (section, value) in yaml {
        lines.append("\(section):")
        if let dict = value as? [String: Any] {
            for (k, v) in dict { lines.append("  \(k): \(dumpValue(v))") }
        } else if let list = value as? [[String: Any]] {
            for item in list {
                lines.append("  - name: \(item["name"] ?? "")")
                for (k, v) in item where k != "name" { lines.append("    \(k): \(dumpValue(v))") }
            }
        } else {
            lines.append("  \(dumpValue(value))")
        }
        lines.append("")
    }
    return lines.joined(separator: "\n")
}

private func dumpValue(_ value: Any) -> String {
    if let b = value as? Bool { return b ? "true" : "false" }
    if let i = value as? Int { return String(i) }
    if let d = value as? Double { return String(d) }
    if let list = value as? [String] { return list.isEmpty ? "[]" : list.map { "'\($0)'" }.joined(separator: ", ") }
    let s = String(describing: value)
    if s.isEmpty { return "\"\"" }
    if s.contains(":") || s.contains(" ") { return "'\(s)'" }
    return s
}
