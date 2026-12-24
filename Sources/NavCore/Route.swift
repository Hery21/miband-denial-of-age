/// One route step as MapKit gives it: a path, then the instruction to follow at the *end* of that path.
/// For example, "Turn right onto Stevens Creek Blvd" comes with the 1 km that leads up to the turn.
public struct Step: Sendable {
    public var instruction: String
    public var path: [Coordinate]

    public init(instruction: String, path: [Coordinate]) {
        self.instruction = instruction
        self.path = path
    }
}

public struct Route: Sendable {
    struct Maneuver: Sendable {
        var instruction: String
        /// Metres from the start of the route.
        var position: Double
    }

    let path: Path
    let maneuvers: [Maneuver]

    public var length: Double { path.length }

    public init(steps: [Step]) {
        var points: [Coordinate] = []
        var ends: [(instruction: String, index: Int)] = []
        for step in steps where !step.path.isEmpty {
            // Steps share their joining point; keep it once.
            let joins = points.last == step.path.first
            points += joins ? Array(step.path.dropFirst()) : step.path
            ends.append((step.instruction, points.count - 1))
        }
        let path = Path(points)
        self.path = path
        maneuvers = ends.compactMap { end in
            let position = path.cumulative[end.index]
            // Nothing to announce at the very start ("Proceed to the route"); arrival has its own alert.
            guard !end.instruction.isEmpty, position > 1, position < path.length - 1 else { return nil }
            return Maneuver(instruction: end.instruction, position: position)
        }
    }
}
