#if os(iOS)
import MapKit
import NavCore
import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var trip: TripModel
    @State private var query = ""

    var body: some View {
        NavigationStack {
            RouteMap(line: trip.line)
                .ignoresSafeArea(edges: .bottom)
                .overlay { if !trip.results.isEmpty { resultList } }
                .safeAreaInset(edge: .bottom) { panel }
                .navigationTitle("Band Maps")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    Button("Test band") { Task { await trip.sendTest() } }
                }
                .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Where to?")
                .onSubmit(of: .search) { Task { await trip.search(query) } }
                .alert("Band Maps", isPresented: Binding(
                    get: { trip.message != nil }, set: { if !$0 { trip.message = nil } })) {
                    Button("OK", role: .cancel) {}
                } message: {
                    Text(trip.message ?? "")
                }
        }
    }

    private var resultList: some View {
        List(trip.results, id: \.self) { item in
            Button {
                query = ""
                Task { await trip.start(to: item) }
            } label: {
                VStack(alignment: .leading) {
                    Text(item.name ?? "Unnamed place").font(.headline)
                    Text(item.placemark.title ?? "").font(.subheadline).foregroundStyle(.secondary)
                }
            }
        }
    }

    @ViewBuilder private var panel: some View {
        VStack(alignment: .leading, spacing: 8) {
            switch trip.phase {
            case .idle:
                Picker("Travel mode", selection: $trip.mode) {
                    Text("Walk").tag(TravelMode.walking)
                    Text("Drive").tag(TravelMode.driving)
                }
                .pickerStyle(.segmented)
            case .starting:
                ProgressView("Finding a route")
                stopButton
            case .rerouting:
                ProgressView("Off route. Finding a new one")
                stopButton
            case .navigating:
                Text(trip.nextDistance).font(.largeTitle.bold())
                Text(trip.nextInstruction).font(.title3)
                Text("\(trip.remaining) to \(trip.destinationName)").foregroundStyle(.secondary)
                stopButton
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding()
        .background(.regularMaterial)
    }

    private var stopButton: some View {
        Button("Stop", role: .destructive) { trip.stop() }.buttonStyle(.bordered)
    }
}

struct RouteMap: UIViewRepresentable {
    var line: MKPolyline?

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> MKMapView {
        let map = MKMapView()
        map.delegate = context.coordinator
        map.showsUserLocation = true
        map.userTrackingMode = .follow
        return map
    }

    func updateUIView(_ map: MKMapView, context: Context) {
        guard context.coordinator.line !== line else { return }
        context.coordinator.line = line
        map.removeOverlays(map.overlays)
        if let line { map.addOverlay(line) }
        map.setUserTrackingMode(line == nil ? .follow : .followWithHeading, animated: true)
    }

    final class Coordinator: NSObject, MKMapViewDelegate {
        var line: MKPolyline?

        func mapView(_ mapView: MKMapView, rendererFor overlay: MKOverlay) -> MKOverlayRenderer {
            let renderer = MKPolylineRenderer(overlay: overlay)
            renderer.strokeColor = .systemBlue
            renderer.lineWidth = 6
            return renderer
        }
    }
}
#endif
