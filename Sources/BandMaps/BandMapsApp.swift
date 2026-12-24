#if os(iOS)
import SwiftUI

@main
struct BandMapsApp: App {
    @StateObject private var trip = TripModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(trip)
                .task { await trip.startFromLaunchArguments() }
        }
    }
}
#endif
