import SwiftUI

struct SettingsView: View {
    @StateObject private var store = ConfigStore()

    var body: some View {
        TabView {
            GeneralTab()
                .tabItem { Label("General", systemImage: "gear") }
                .environmentObject(store)
            StreamsTab()
                .tabItem { Label("Streams", systemImage: "video.fill") }
                .environmentObject(store)
            NotificationsTab()
                .tabItem { Label("Notifications", systemImage: "bell.fill") }
                .environmentObject(store)
            AdvancedTab()
                .tabItem { Label("Advanced", systemImage: "gearshape.2.fill") }
                .environmentObject(store)
        }
        .padding()
        .frame(minWidth: 720, minHeight: 480)
        .background(Theme.background)
        .foregroundStyle(.primary)
        .onAppear { store.reload() }
    }
}
