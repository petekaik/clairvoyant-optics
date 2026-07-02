import Foundation
import SwiftUI

@main
struct ClairvoyantSettingsApp: App {
    init() {
        print("ClairvoyantSettings launched")
    }
    var body: some Scene {
        WindowGroup {
            SettingsView()
        }
        .windowStyle(.automatic)
        .windowResizability(.contentSize)
        .commands {
            CommandGroup(replacing: .newItem) { }
        }
    }
}
