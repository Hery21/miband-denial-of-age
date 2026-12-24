import Foundation

public struct Coordinate: Equatable, Sendable {
    public var latitude: Double
    public var longitude: Double

    public init(_ latitude: Double, _ longitude: Double) {
        self.latitude = latitude
        self.longitude = longitude
    }

    static let earthRadius = 6_371_000.0

    /// Metres east and north of `origin`. Accurate enough over a few kilometres.
    func offset(from origin: Coordinate) -> (x: Double, y: Double) {
        let rad = Double.pi / 180
        let x = (longitude - origin.longitude) * rad * cos(origin.latitude * rad) * Self.earthRadius
        let y = (latitude - origin.latitude) * rad * Self.earthRadius
        return (x, y)
    }

    public func distance(to other: Coordinate) -> Double {
        let p = other.offset(from: self)
        return (p.x * p.x + p.y * p.y).squareRoot()
    }
}

/// Where a point falls on a path.
struct PathMatch {
    /// Metres from the start of the path.
    var progress: Double
    /// Metres between the point and the path.
    var offset: Double
}

struct Path: Sendable {
    let points: [Coordinate]
    /// Metres from the start to each point.
    let cumulative: [Double]

    var length: Double { cumulative.last ?? 0 }

    init(_ points: [Coordinate]) {
        self.points = points
        var total = 0.0
        var sums: [Double] = []
        for (i, p) in points.enumerated() {
            if i > 0 { total += points[i - 1].distance(to: p) }
            sums.append(total)
        }
        cumulative = sums
    }

    /// The closest place on the path, looking only at `range` (metres) if given.
    func match(_ point: Coordinate, in range: ClosedRange<Double>? = nil) -> PathMatch? {
        guard let first = points.first else { return nil }
        if points.count == 1 { return PathMatch(progress: 0, offset: first.distance(to: point)) }
        var best: PathMatch?
        for i in 1..<points.count {
            if let range, cumulative[i] < range.lowerBound || cumulative[i - 1] > range.upperBound { continue }
            // Work in metres around the point, so the point is at (0, 0).
            let a = points[i - 1].offset(from: point), b = points[i].offset(from: point)
            let dx = b.x - a.x, dy = b.y - a.y
            let squared = dx * dx + dy * dy
            let t = squared == 0 ? 0 : min(1, max(0, -(a.x * dx + a.y * dy) / squared))
            let x = a.x + t * dx, y = a.y + t * dy
            let offset = (x * x + y * y).squareRoot()
            if offset < (best?.offset ?? .infinity) {
                best = PathMatch(progress: cumulative[i - 1] + t * (cumulative[i] - cumulative[i - 1]), offset: offset)
            }
        }
        return best
    }
}
