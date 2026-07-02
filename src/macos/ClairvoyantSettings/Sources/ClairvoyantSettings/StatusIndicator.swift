import SwiftUI

struct StatusIndicator: View {
    @EnvironmentObject var store: ConfigStore

    var body: some View {
        HStack(spacing: 6) {
            Circle()
                .fill(statusColor)
                .frame(width: 8, height: 8)
            Text(store.ipc.status.label)
                .font(.caption)
                .foregroundStyle(.secondary)
            if let err = store.lastError, store.ipc.status != .connected {
                Text("— \(err)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                    .truncationMode(.tail)
            }
            Spacer()
            Button("Reconnect", action: { store.reload() })
                .buttonStyle(.borderless)
                .font(.caption)
        }
        .padding(.vertical, 4)
    }

    private var statusColor: Color {
        switch store.ipc.status {
        case .connected: return Theme.success
        case .connecting: return Theme.warning
        case .disconnected: return Theme.destructive
        }
    }
}
