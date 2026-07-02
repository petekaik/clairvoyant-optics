// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "ClairvoyantSettings",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "ClairvoyantSettings", targets: ["ClairvoyantSettings"])
    ],
    targets: [
        .executableTarget(
            name: "ClairvoyantSettings",
            swiftSettings: [.enableExperimentalFeature("StrictConcurrency")]
        )
    ]
)
