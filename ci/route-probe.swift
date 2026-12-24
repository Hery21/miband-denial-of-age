// Prints real MapKit steps, to see whether an instruction belongs to the start or end of its path.
import Foundation
import MapKit

func place(_ lat: Double, _ lon: Double) -> MKMapItem {
    MKMapItem(placemark: MKPlacemark(coordinate: .init(latitude: lat, longitude: lon)))
}
func heading(_ a: CLLocationCoordinate2D, _ b: CLLocationCoordinate2D) -> Int {
    let x = (b.longitude - a.longitude) * cos(a.latitude * .pi / 180), y = b.latitude - a.latitude
    return (Int(atan2(x, y) * 180 / .pi) + 360) % 360
}
let trips = [("Cupertino", place(37.3349, -122.0090), place(37.3230, -122.0322)),
             ("Jakarta", place(-6.1754, 106.8272), place(-6.1950, 106.8230))]
for (name, from, to) in trips {
    for type in [MKDirectionsTransportType.automobile, .walking] {
        let request = MKDirections.Request()
        request.source = from; request.destination = to; request.transportType = type
        do {
            let route = try await MKDirections(request: request).calculate().routes[0]
            print("PROBE \(name) type=\(type.rawValue) \(Int(route.distance)) m")
            for s in route.steps {
                let n = s.polyline.pointCount, p = s.polyline.points()
                let h = n > 1 ? "\(heading(p[0].coordinate, p[1].coordinate)) -> \(heading(p[n-2].coordinate, p[n-1].coordinate))" : "-"
                print("PROBE   \(Int(s.distance)) m, \(n) pts, heading \(h): \(s.instructions)")
            }
        } catch { print("PROBE \(name) failed: \(error)") }
    }
}
