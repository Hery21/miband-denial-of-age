import XCTest
@testable import NavCore

final class NavigatorTests: XCTestCase {
    /// A place given in metres east and north of a fixed point in Jakarta.
    func at(_ x: Double, _ y: Double) -> Coordinate {
        let lat = -6.2, metresPerDegree = Coordinate.earthRadius * .pi / 180
        return Coordinate(lat + y / metresPerDegree, 106.8 + x / (metresPerDegree * cos(lat * .pi / 180)))
    }

    /// 500 m north, right turn, 500 m east.
    var corner: Route {
        Route(steps: [
            // MapKit starts with an empty one-point step.
            Step(instruction: "", path: [at(0, 0)]),
            Step(instruction: "Turn right", path: [at(0, 0), at(0, 500)]),
            Step(instruction: "Arrive at the destination", path: [at(0, 500), at(500, 500)]),
        ])
    }

    func fix(_ c: Coordinate, t: Double, speed: Double = 1.4, accuracy: Double = 5) -> Fix {
        Fix(coordinate: c, accuracy: accuracy, speed: speed, time: Date(timeIntervalSince1970: t))
    }

    func travel(_ nav: inout Navigator, _ points: [Coordinate], speed: Double = 1.4, from t: Double = 0) -> [Guidance] {
        points.enumerated().compactMap { nav.update(fix($1, t: t + Double($0), speed: speed)) }
    }

    func turnDistances(_ guidance: [Guidance]) -> [Double] {
        guidance.compactMap { if case let .turn(_, d) = $0 { d } else { nil } }
    }

    func testRouteLengthAndManeuvers() {
        XCTAssertEqual(corner.length, 1000, accuracy: 1)
        XCTAssertEqual(corner.maneuvers.map(\.instruction), ["Turn right"])
        XCTAssertEqual(corner.maneuvers[0].position, 500, accuracy: 1)
    }

    func testWalkingGivesTwoTurnAlertsThenArrival() {
        var nav = Navigator(route: corner, mode: .walking)
        let north = stride(from: 0.0, through: 500, by: 5).map { at(0, $0) }
        let east = stride(from: 5.0, through: 500, by: 5).map { at($0, 500) }
        let result = travel(&nav, north + east)
        let turns = turnDistances(result)
        XCTAssertEqual(turns.count, 2)
        XCTAssertEqual(turns[0], 80, accuracy: 6)
        XCTAssertEqual(turns[1], 25, accuracy: 6)
        XCTAssertEqual(result.last, .arrived)
        XCTAssertEqual(result.count, 3)
        XCTAssertTrue(nav.isFinished)
    }

    func testDrivingFastAlertsEarlier() {
        var nav = Navigator(route: corner, mode: .driving)
        let turns = turnDistances(travel(&nav, stride(from: 0.0, through: 480, by: 5).map { at(0, $0) }, speed: 14))
        XCTAssertEqual(turns.count, 2)
        XCTAssertEqual(turns[0], 420, accuracy: 6)
        XCTAssertEqual(turns[1], 126, accuracy: 6)
    }

    func testStartingCloseToATurnGivesOneAlert() {
        var nav = Navigator(route: corner, mode: .walking)
        XCTAssertEqual(turnDistances(travel(&nav, [at(0, 485), at(0, 490)])).count, 1)
    }

    func testLeavingTheRouteTakesFiveSeconds() {
        var nav = Navigator(route: corner, mode: .walking)
        XCTAssertNil(nav.update(fix(at(0, 100), t: 0)))
        XCTAssertNil(nav.update(fix(at(90, 100), t: 1)))
        XCTAssertNil(nav.update(fix(at(90, 100), t: 5)))
        XCTAssertEqual(nav.update(fix(at(90, 100), t: 6)), .offRoute)
        XCTAssertNil(nav.update(fix(at(90, 100), t: 20)))
    }

    func testHeadingToARouteThatStartsFarAwayIsNotOffRoute() {
        var nav = Navigator(route: corner, mode: .walking)
        let approach = stride(from: -300.0, through: 0, by: 5).map { at($0, 0) }
        XCTAssertEqual(travel(&nav, approach), [])
        XCTAssertEqual(nav.remaining, 1000, accuracy: 5)
    }

    func testWalkingAwayBeforeReachingTheRouteIsOffRoute() {
        var nav = Navigator(route: corner, mode: .walking)
        let away = stride(from: -300.0, through: -450, by: -5).map { at($0, 0) }
        XCTAssertEqual(travel(&nav, away), [.offRoute])
    }

    func testOneGpsJumpIsNotOffRoute() {
        var nav = Navigator(route: corner, mode: .walking)
        XCTAssertNil(nav.update(fix(at(0, 100), t: 0)))
        XCTAssertNil(nav.update(fix(at(90, 100), t: 1)))
        XCTAssertNil(nav.update(fix(at(0, 105), t: 4)))
        XCTAssertNil(nav.update(fix(at(90, 105), t: 7)))
    }

    func testWalkingBackAlongTheRouteIsOffRoute() {
        var nav = Navigator(route: corner, mode: .walking)
        _ = travel(&nav, stride(from: 0.0, through: 300, by: 5).map { at(0, $0) })
        let back = travel(&nav, stride(from: 300.0, through: 150, by: -5).map { at(0, $0) }, from: 100)
        XCTAssertEqual(back, [.offRoute])
    }

    func testPoorOrInvalidFixesAreIgnored() {
        var nav = Navigator(route: corner, mode: .walking)
        for t in 0..<20 {
            XCTAssertNil(nav.update(fix(at(900, 0), t: Double(t), accuracy: 200)))
            XCTAssertNil(nav.update(fix(at(900, 0), t: Double(t), accuracy: -1)))
        }
        XCTAssertFalse(nav.isFinished)
    }

    func testRouteThatPassesItsStartDoesNotSkipToTheEnd() {
        let loop = Route(steps: [
            Step(instruction: "Right", path: [at(0, 0), at(0, 400)]),
            Step(instruction: "Right again", path: [at(0, 400), at(400, 400)]),
            Step(instruction: "Right once more", path: [at(400, 400), at(400, 0)]),
            Step(instruction: "Home", path: [at(400, 0), at(0, 0)]),
        ])
        var nav = Navigator(route: loop, mode: .walking)
        XCTAssertEqual(travel(&nav, [at(0, 0), at(0, 5), at(0, 10)]), [])
        XCTAssertEqual(nav.remaining, 1590, accuracy: 5)
    }

    func testEmptyRouteIsHarmless() {
        var nav = Navigator(route: Route(steps: []), mode: .walking)
        XCTAssertNil(nav.update(fix(at(0, 0), t: 0)))
    }

    func testBandText() {
        XCTAssertEqual(BandText(.turn(instruction: "Turn left onto Jl. Sudirman", distance: 203), destination: "x"),
                       BandText(title: "In 200 m", body: "Turn left onto Jl. Sudirman"))
        XCTAssertEqual(BandText(.arrived, destination: "Monas"), BandText(title: "Arrived", body: "Monas"))
        XCTAssertEqual(BandText.distance(3), "10 m")
        XCTAssertEqual(BandText.distance(996), "1.0 km")
        XCTAssertEqual(BandText.distance(1540), "1.5 km")
    }
}
