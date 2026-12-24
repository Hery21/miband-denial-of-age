/// One route step: an instruction, then the path to follow after doing it.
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
        var starts: [(instruction: String, index: Int)] = []
        for step in steps where !step.path.isEmpty {
            // Steps share their joining point; keep it once.
            let joins = points.last == step.path.first
            starts.append((step.instruction, joins ? points.count - 1 : points.count))
            points += joins ? Array(step.path.dropFirst()) : step.path
        }
        let path = Path(points)
        self.path = path
        maneuvers = starts.compactMap { start in
            let position = path.cumulative[start.index]
            // Nothing to announce at the very start; arrival has its own alert.
            guard !start.instruction.isEmpty, position > 1, position < path.length - 1 else { return nil }
            return Maneuver(instruction: start.instruction, position: position)
        }
    }
}
