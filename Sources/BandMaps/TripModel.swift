#if os(iOS)
import CoreLocation
import MapKit
import NavCore

@MainActor
final class TripModel: NSObject, ObservableObject, CLLocationManagerDelegate {
    enum Phase: Equatable { case idle, starting, navigating, rerouting }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var results: [MKMapItem] = []
    @Published private(set) var line: MKPolyline?
    @Published private(set) var nextInstruction = ""
    @Published private(set) var nextDistance = ""
    @Published private(set) var remaining = ""
    @Published private(set) var destinationName = ""
    @Published var message: String?
    @Published var mode = TravelMode.walking

    private let manager = CLLocationManager()
    private let notifier = BandNotifier()
    private var navigator: Navigator?
    private var destination: MKMapItem?
    private var lastLocation: CLLocation?
    private var routing: Task<Void, Never>?

    override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBestForNavigation
        manager.pausesLocationUpdatesAutomatically = false
    }

    func prepare() {
        manager.requestWhenInUseAuthorization()
    }

    // MARK: Search

    func search(_ text: String) async {
        let request = MKLocalSearch.Request()
        request.naturalLanguageQuery = text
        if let here = manager.location ?? lastLocation {
            request.region = MKCoordinateRegion(center: here.coordinate, latitudinalMeters: 20_000, longitudinalMeters: 20_000)
        }
        do {
            results = try await MKLocalSearch(request: request).start().mapItems
            if results.isEmpty { message = "No places found." }
        } catch {
            results = []
            message = "Search failed: \(error.localizedDescription)"
        }
    }

    // MARK: Trip

    func start(to item: MKMapItem, askForNotifications: Bool = true) async {
        stop()
        results = []
        destination = item
        destinationName = item.name ?? "Destination"
        phase = .starting
        if askForNotifications, !(await notifier.requestPermission()) {
            message = "Notifications are off, so the band can't buzz. Turn them on in Settings."
        }
        guard phase == .starting else { return }  // cancelled while the question was open
        switch manager.authorizationStatus {
        case .authorizedWhenInUse, .authorizedAlways, .notDetermined:
            break
        default:
            stop()
            message = "Band Maps needs your location. Turn it on in Settings."
            return
        }
        manager.requestWhenInUseAuthorization()
        manager.activityType = mode == .walking ? .fitness : .automotiveNavigation
        // Keeps directions coming while the phone is locked.
        manager.allowsBackgroundLocationUpdates = true
        manager.showsBackgroundLocationIndicator = true
        lastLocation = nil
        manager.startUpdatingLocation()  // the first good fix requests the route
    }

    func stop() {
        routing?.cancel()
        routing = nil
        manager.stopUpdatingLocation()
        manager.allowsBackgroundLocationUpdates = false
        navigator = nil
        destination = nil
        line = nil
        nextInstruction = ""
        nextDistance = ""
        remaining = ""
        phase = .idle
    }

    func sendTest() async {
        guard await notifier.requestPermission() else {
            message = "Notifications are off. Turn them on in Settings."
            return
        }
        // The delay leaves time to lock the phone.
        notifier.send(BandText(title: "In 200 m", body: "Test: turn left"), after: 5)
        message = "Lock your phone now. The band should buzz in 5 seconds."
    }

    private func findRoute() {
        guard routing == nil, let destination else { return }
        routing = Task {
            while !Task.isCancelled {
                do {
                    let request = MKDirections.Request()
                    request.source = lastLocation.map { MKMapItem(placemark: MKPlacemark(coordinate: $0.coordinate)) }
                    request.destination = destination
                    request.transportType = mode == .walking ? .walking : .automobile
                    let response = try await MKDirections(request: request).calculate()
                    guard !Task.isCancelled else { return }
                    if let route = response.routes.first {
                        begin(route)
                        routing = nil
                        return
                    }
                    throw MKError(.directionsNotFound)
                } catch {
                    guard !Task.isCancelled else { return }
                    if phase == .starting {
                        stop()
                        message = "No route found: \(error.localizedDescription)"
                        return
                    }
                    // Lost mid-trip, often with no signal: keep trying.
                    try? await Task.sleep(nanoseconds: 15_000_000_000)
                }
            }
        }
    }

    private func begin(_ found: MKRoute) {
        let steps = found.steps.map { Step(instruction: $0.instructions, path: $0.polyline.coordinates) }
        let route = Route(steps: steps)
        navigator = Navigator(route: route, mode: mode)
        line = found.polyline
        phase = .navigating
        print("ROUTE \(Int(route.length)) m, \(steps.count) steps")
        #if targetEnvironment(simulator)
        if isDemo { replay(steps.flatMap(\.path)) }
        #endif
        showProgress()
    }

    private func showProgress() {
        guard let navigator else { return }
        remaining = BandText.distance(navigator.remaining)
        nextInstruction = navigator.next?.instruction ?? "Continue to \(destinationName)"
        nextDistance = BandText.distance(navigator.next?.distance ?? navigator.remaining)
    }

    private func handle(_ location: CLLocation) {
        guard phase != .idle else { return }
        // Skip cached fixes from before the trip.
        guard location.horizontalAccuracy >= 0, location.timestamp.timeIntervalSinceNow > -10 else { return }
        lastLocation = location
        if navigator == nil {
            if location.horizontalAccuracy <= 100 { findRoute() }
            return
        }
        let fix = Fix(
            coordinate: Coordinate(location.coordinate.latitude, location.coordinate.longitude),
            accuracy: location.horizontalAccuracy, speed: location.speed, time: location.timestamp)
        let guidance = navigator?.update(fix)
        #if targetEnvironment(simulator)
        print("FIX \(fix.coordinate.latitude),\(fix.coordinate.longitude) accuracy \(fix.accuracy) speed \(fix.speed)",
              "left \(Int(navigator?.remaining ?? -1)) m")
        #endif
        showProgress()
        guard let guidance else { return }
        notifier.send(BandText(guidance, destination: destinationName))
        switch guidance {
        case .turn:
            break
        case .offRoute:
            navigator = nil
            phase = .rerouting
            findRoute()
        case .arrived:
            stop()
            message = "You have arrived."
        }
    }

    // MARK: Core Location (called on the main thread, where the manager was made)

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        MainActor.assumeIsolated { locations.forEach(handle) }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        // Other errors, such as no fix yet, are temporary and Core Location keeps trying.
        guard (error as? CLError)?.code == .denied else { return }
        MainActor.assumeIsolated {
            guard phase != .idle else { return }
            stop()
            message = "Band Maps needs your location. Turn it on in Settings."
        }
    }

    // MARK: Simulator test

    #if targetEnvironment(simulator)
    private var isDemo = false

    /// Feeds the route to the app as if you were driving it, 25 m at a time, starting with the way to the road.
    /// Moving the simulator with `simctl location` had no effect on CI.
    private func replay(_ path: [Coordinate]) {
        isDemo = false  // once is enough, even if the trip gets a new route
        guard let here = lastLocation?.coordinate else { return }
        let points = [Coordinate(here.latitude, here.longitude)] + path
        Task {
            for (a, b) in zip(points, points.dropFirst()) {
                let count = Int((a.distance(to: b) / 25).rounded(.up))
                for i in 0..<count {
                    let t = Double(i + 1) / Double(count)
                    let place = CLLocationCoordinate2D(latitude: a.latitude + (b.latitude - a.latitude) * t,
                                                       longitude: a.longitude + (b.longitude - a.longitude) * t)
                    locationManager(manager, didUpdateLocations: [CLLocation(
                        coordinate: place, altitude: 0, horizontalAccuracy: 5, verticalAccuracy: 5,
                        course: -1, speed: 14, timestamp: Date())])
                    try? await Task.sleep(nanoseconds: 300_000_000)
                }
            }
        }
    }
    #endif

    /// `-demoTo lat,lon` starts a trip without touching the screen. Used by CI.
    func startFromLaunchArguments() async {
        #if targetEnvironment(simulator)
        let parts = (UserDefaults.standard.string(forKey: "demoTo") ?? "").split(separator: ",").compactMap { Double($0) }
        if parts.count == 2 {
            mode = .driving
            isDemo = true
            let item = MKMapItem(placemark: MKPlacemark(coordinate: .init(latitude: parts[0], longitude: parts[1])))
            item.name = "Demo destination"
            print("DEMO starting")
            // The permission question would wait for a tap.
            await start(to: item, askForNotifications: false)
            return
        }
        #endif
        prepare()
    }
}

extension MKPolyline {
    var coordinates: [Coordinate] {
        (0..<pointCount).map {
            let c = points()[$0].coordinate
            return Coordinate(c.latitude, c.longitude)
        }
    }
}
#endif
