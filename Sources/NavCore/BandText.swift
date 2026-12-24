import Foundation

/// Short title and body for the band's small screen.
public struct BandText: Equatable, Sendable {
    public var title: String
    public var body: String

    public init(title: String, body: String) {
        self.title = title
        self.body = body
    }

    public init(_ guidance: Guidance, destination: String) {
        switch guidance {
        case let .turn(instruction, distance):
            self.init(title: "In \(Self.distance(distance))", body: instruction)
        case .offRoute:
            self.init(title: "Off route", body: "Finding a new route")
        case .arrived:
            self.init(title: "Arrived", body: destination)
        }
    }

    public static func distance(_ metres: Double) -> String {
        let rounded = max(10, Int((metres / 10).rounded()) * 10)
        if rounded < 1000 { return "\(rounded) m" }
        return String(format: "%.1f km", metres / 1000)
    }
}
