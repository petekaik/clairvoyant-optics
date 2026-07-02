import Foundation
import SwiftUI

/// Light/Dark mode-aware semantic color helpers. Uses Apple semantic colors only.
enum Theme {
    static var background: Color { Color(.windowBackgroundColor) }
    static var secondaryBackground: Color { Color(.controlBackgroundColor) }
    static var label: Color { Color(.textColor) }
    static var secondaryLabel: Color { Color(.secondaryLabelColor) }
    static var tertiaryLabel: Color { Color(.tertiaryLabelColor) }
    static var accent: Color { Color(.controlAccentColor) }
    static var separator: Color { Color(.separatorColor) }
    static var destructive: Color { Color(.systemRed) }
    static var success: Color { Color(.systemGreen) }
    static var warning: Color { Color(.systemOrange) }
}
