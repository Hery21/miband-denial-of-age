// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "BandMaps",
    platforms: [.iOS(.v16), .macOS(.v13)],
    products: [
        // xtool expects exactly one library product: the app.
        .library(name: "BandMaps", targets: ["BandMaps"]),
    ],
    targets: [
        .target(name: "NavCore"),
        .target(name: "BandMaps", dependencies: ["NavCore"]),
        .testTarget(name: "NavCoreTests", dependencies: ["NavCore"]),
    ],
    swiftLanguageModes: [.v5]
)
