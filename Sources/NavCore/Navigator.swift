import Foundation

public enum TravelMode: String, CaseIterable, Sendable {
    case walking, driving
}

public struct Fix: Sendable {
    public var coordinate: Coordinate
    /// Metres; negative means invalid, as in Core Location.
    public var accuracy: Double
    /// Metres per second; negative means unknown.
    public var speed: Double
    public var time: Date

    public init(coordinate: Coordinate, accuracy: Double, speed: Double, time: Date) {
        self.coordinate = coordinate
        self.accuracy = accuracy
        self.speed = speed
        self.time = time
    }
}

public enum Guidance: Equatable, Sendable {
    case turn(instruction: String, distance: Double)
    case offRoute
    case arrived
}

/// Turns location fixes into the few moments worth a buzz on the wrist.
public struct Navigator: Sendable {
    public private(set) var remaining: Double
    public private(set) var next: (instruction: String, distance: Double)?
    public private(set) var isFinished = false

    private let route: Route
    private let mode: TravelMode
    private var progress = 0.0
    private var furthest = 0.0
    private var strayingSince: Date?
    /// Until you first reach the route: the closest you have come to it.
    private var approach: Double? = .infinity
    private var alerted: [Int: Stage] = [:]

    private enum Stage: Int { case early = 1, close = 2 }

    static let worstUsableAccuracy = 65.0
    static let strayDistance = 40.0
    static let approachSlack = 80.0
    static let backtrackDistance = 60.0
    static let strayTime: TimeInterval = 5
    static let arrivalDistance = 25.0

    public init(route: Route, mode: TravelMode) {
        self.route = route
        self.mode = mode
        remaining = route.length
        next = route.maneuvers.first.map { ($0.instruction, $0.position) }
    }

    /// Returns at most one alert. After `.offRoute` or `.arrived` this navigator is finished.
    public mutating func update(_ fix: Fix) -> Guidance? {
        guard !isFinished, fix.accuracy >= 0, fix.accuracy <= Self.worstUsableAccuracy else { return nil }
        let allowed = max(Self.strayDistance, fix.accuracy)

        // Look near the last position first, so a route that crosses itself doesn't skip ahead.
        let window = (progress - 100)...(progress + 500)
        var found = route.path.match(fix.coordinate, in: window)
        if found == nil || found!.offset > allowed { found = route.path.match(fix.coordinate) }
        guard let match = found else { return nil }

        if let closest = approach {
            if match.offset <= allowed {
                approach = nil
            } else {
                // Routes start on a road, which can be far from a park or a mall. Allow time to get there.
                approach = min(closest, match.offset)
                if match.offset <= approach! + Self.approachSlack {
                    strayingSince = nil
                    return nil
                }
            }
        }
        if match.offset > allowed || match.progress < furthest - Self.backtrackDistance {
            let since = strayingSince ?? fix.time
            strayingSince = since
            guard fix.time.timeIntervalSince(since) >= Self.strayTime else { return nil }
            isFinished = true
            return .offRoute
        }
        strayingSince = nil
        progress = match.progress
        furthest = max(furthest, progress)
        remaining = max(0, route.length - progress)

        if remaining <= Self.arrivalDistance {
            isFinished = true
            next = nil
            return .arrived
        }

        guard let index = route.maneuvers.firstIndex(where: { $0.position > progress }) else {
            next = nil
            return nil
        }
        let maneuver = route.maneuvers[index]
        let distance = maneuver.position - progress
        next = (maneuver.instruction, distance)

        let (early, close) = alertDistances(speed: fix.speed)
        let stage: Stage? = distance <= close ? .close : distance <= early ? .early : nil
        guard let stage, stage.rawValue > (alerted[index]?.rawValue ?? 0) else { return nil }
        alerted[index] = stage
        return .turn(instruction: maneuver.instruction, distance: distance)
    }

    /// The faster you go, the sooner you need to know.
    private func alertDistances(speed: Double) -> (early: Double, close: Double) {
        switch mode {
        case .walking:
            return (80, 25)
        case .driving:
            let speed = max(0, speed)
            return (min(1000, max(250, speed * 30)), min(300, max(60, speed * 9)))
        }
    }
}
